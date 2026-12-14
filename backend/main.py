import asyncio
import io
import re
import zipfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from . import __version__
from .config import cfg
from .ratelimit import Limiter, client_key
from .spotify import Spotify, SpotifyError
from .ui import APP_HTML, FALLBACK_HOME, LEGAL_HTML, docs_html

BASE_DIR = Path(__file__).resolve().parent.parent
HOME_EXTS = {
    ".css", ".js", ".mjs", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico",
    ".woff", ".woff2", ".ttf", ".otf", ".json", ".txt", ".md", ".map", ".webmanifest",
}

app = FastAPI(
    title="Spotificated",
    version=__version__,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

limiter = Limiter(cfg.rate_limit, cfg.rate_window)

URL_RE = re.compile(
    r"open\.spotify\.com/(?:intl-[a-z]{2}(?:-[a-zA-Z]{2})?/)?"
    r"(track|album|playlist|episode|artist)/([A-Za-z0-9]{22})",
    re.I,
)
URI_RE = re.compile(r"spotify:(?:user:[^:]+:)?(track|album|playlist|episode|artist):([A-Za-z0-9]{22})", re.I)
ID_RE = re.compile(r"^[A-Za-z0-9]{22}$")
BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class Req(BaseModel):
    query: str = Field(..., min_length=1, max_length=2048)
    limit: int = Field(default=cfg.default_limit, ge=1, le=cfg.max_limit)
    format: str = "json"
    include_lyrics: bool = True


@app.exception_handler(SpotifyError)
async def _oops(request, exc):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.code, "detail": exc.message})


@app.middleware("http")
async def _ratelimit(request: Request, call_next):
    path = request.url.path
    if cfg.rate_enabled and path.startswith("/api/") and path != "/api/health":
        ok, remaining, retry = limiter.check(client_key(request))
        if not ok:
            return JSONResponse(
                status_code=429,
                content={"error": "rate_limited", "detail": "too many requests, retry in %d seconds" % retry},
                headers={
                    "Retry-After": str(retry),
                    "X-RateLimit-Limit": str(cfg.rate_limit),
                    "X-RateLimit-Remaining": "0",
                },
            )
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(cfg.rate_limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
    return await call_next(request)


def parse_q(raw):
    t = (raw or "").strip()
    if not t:
        return {"kind": "search", "term": "", "id": None}
    m = URL_RE.search(t) or URI_RE.search(t)
    if m:
        return {"kind": m.group(1).lower(), "id": m.group(2), "term": None}
    if ID_RE.match(t):
        return {"kind": "track", "id": t, "term": None}
    return {"kind": "search", "term": t, "id": None}


def ts(ms):
    try:
        n = max(0, int(ms or 0))
    except (TypeError, ValueError):
        n = 0
    m, r = divmod(n, 60000)
    return "%02d:%05.2f" % (m, r / 1000.0)


def lrc(lyrics):
    lines = (lyrics or {}).get("lines") or []
    return "\n".join("[%s] %s" % (ts(l.get("startTimeMs")), l.get("words", "")) for l in lines)


def plain(lyrics):
    lines = (lyrics or {}).get("lines") or []
    return "\n".join(str(l.get("words", "")) for l in lines)


def dc_of(request):
    return (request.headers.get("x-sp-dc") or "").strip() or None


def safe(name, fallback):
    n = BAD.sub("_", name or "").strip(" .")
    return (n or fallback)[:120]


async def attach(sp, tracks, fmt):
    sem = asyncio.Semaphore(4)

    async def one(e):
        tid = e.get("id")
        if not tid:
            e["lyrics"] = None
            e["error"] = "missing track id"
            return
        async with sem:
            try:
                lyr = await sp.lyrics(tid)
            except SpotifyError as ex:
                e["lyrics"] = None
                e["error"] = ex.message
                return
            except Exception as ex:
                e["lyrics"] = None
                e["error"] = "unexpected: %s" % ex
                return
        e["lyrics"] = lyr
        if lyr is None:
            e["error"] = "no lyrics on spotify for this one"
            return
        if fmt == "lrc":
            e["lrc"] = lrc(lyr)
        elif fmt == "text":
            e["text"] = plain(lyr)

    await asyncio.gather(*[one(t) for t in tracks])


async def collect(sp, req):
    q = parse_q(req.query)
    kind = q["kind"]
    cands = []
    if kind == "search":
        found = await sp.search(q["term"], 5)
        if not found:
            raise SpotifyError("nothing matched that search", 404, "not_found")
        cands = found
        tracks = [dict(found[0])]
        src = {"kind": "search", "term": q["term"], "input": req.query}
    elif kind == "episode":
        raise SpotifyError("podcast episodes arent supported", 400, "unsupported")
    elif kind == "artist":
        raise SpotifyError("artist links arent supported, use a track album or playlist", 400, "unsupported")
    elif kind == "track":
        tracks = [await sp.track(q["id"])]
        src = {"kind": "track", "id": q["id"], "input": req.query}
    elif kind == "album":
        meta, tracks = await sp.album(q["id"], req.limit)
        src = dict(meta, input=req.query)
    elif kind == "playlist":
        meta, tracks = await sp.playlist(q["id"], req.limit)
        src = dict(meta, input=req.query)
    else:
        raise SpotifyError("couldnt understand that input", 400, "bad_query")

    if req.include_lyrics and tracks:
        await sp.ensure_token()
        await attach(sp, tracks, req.format)

    return {
        "source": src,
        "candidates": cands,
        "count": len(tracks),
        "lyricsAvailable": sum(1 for t in tracks if t.get("lyrics")),
        "tracks": tracks,
    }


def home_root():
    p = Path(cfg.home_dir)
    return p if p.is_absolute() else BASE_DIR / p


def home_file():
    root = home_root()
    for name in ("mainpage.html", "index.html"):
        f = root / name
        if f.is_file():
            return f
    return None


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index():
    f = home_file()
    if f is not None:
        return HTMLResponse(f.read_text(encoding="utf-8", errors="replace"))
    return HTMLResponse(FALLBACK_HOME)


@app.get("/app", response_class=HTMLResponse, include_in_schema=False)
async def app_page():
    return HTMLResponse(APP_HTML)


@app.get("/docs", response_class=HTMLResponse, include_in_schema=False)
async def docs_page():
    return HTMLResponse(docs_html())


@app.get("/legal", response_class=HTMLResponse, include_in_schema=False)
async def legal_page():
    return HTMLResponse(LEGAL_HTML)


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    f = home_root() / "favicon.ico"
    if f.is_file():
        return FileResponse(f, media_type="image/x-icon")
    return Response(status_code=204)


@app.get("/{asset}", include_in_schema=False)
async def home_asset(asset: str):
    if not asset or Path(asset).name != asset:
        raise HTTPException(status_code=404)
    f = home_root() / asset
    if f.is_file() and f.suffix.lower() in HOME_EXTS:
        return FileResponse(f)
    raise HTTPException(status_code=404)


@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "version": __version__,
        "authMode": cfg.auth_mode,
        "cookieConfigured": cfg.has_cookie,
        "clientCredentialsConfigured": cfg.has_app,
        "acceptsPerRequestCookie": True,
        "homeDir": cfg.home_dir,
        "rateLimit": {"requests": cfg.rate_limit, "window": cfg.rate_window, "enabled": cfg.rate_enabled},
        "limits": {"default": cfg.default_limit, "max": cfg.max_limit},
    }


@app.post("/api/scrape")
async def scrape(req: Req, request: Request):
    async with Spotify(dc_of(request)) as sp:
        return await collect(sp, req)


@app.post("/api/download")
async def download(req: Req, request: Request):
    req = req.model_copy(update={"format": "lrc"})
    async with Spotify(dc_of(request)) as sp:
        res = await collect(sp, req)
    buf = io.BytesIO()
    n = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, e in enumerate(res["tracks"], 1):
            body = e.get("lrc") or lrc(e.get("lyrics"))
            if not body.strip():
                continue
            who = ", ".join(e.get("artists") or [])
            stem = safe("%02d %s - %s" % (i, who, e.get("name") or "untitled"), "track-%d" % i)
            z.writestr(stem + ".lrc", body)
            n += 1
    if not n:
        raise SpotifyError("no lyrics to download", 404, "no_lyrics")
    s = res["source"]
    name = safe(s.get("name") or s.get("term"), "spotify")
    return Response(
        buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="%s-lyrics.zip"' % name},
    )


@app.get("/api/track/{track_id}")
async def api_track(track_id: str, request: Request, include_lyrics: bool = True):
    r = Req(query=track_id, limit=1, include_lyrics=include_lyrics)
    async with Spotify(dc_of(request)) as sp:
        return await collect(sp, r)


@app.get("/api/lyrics/{track_id}")
async def api_lyrics(track_id: str, request: Request, format: str = "json"):
    async with Spotify(dc_of(request)) as sp:
        lyr = await sp.lyrics(track_id)
    if lyr is None:
        raise SpotifyError("no lyrics on spotify for that track", 404, "no_lyrics")
    if format == "lrc":
        return Response(lrc(lyr), media_type="text/plain; charset=utf-8")
    if format == "text":
        return Response(plain(lyr), media_type="text/plain; charset=utf-8")
    return {"trackId": track_id, "lyrics": lyr}


@app.get("/api/search")
async def api_search(request: Request, q: str, limit: int = 5):
    async with Spotify(dc_of(request)) as sp:
        tracks = await sp.search(q, max(1, min(limit, 50)))
    return {"query": q, "count": len(tracks), "tracks": tracks}


@app.get("/api/collection/{kind}/{identifier}")
async def api_collection(
    kind: str,
    identifier: str,
    request: Request,
    limit: int = cfg.default_limit,
    include_lyrics: bool = True,
    format: str = "json",
):
    if kind not in ("album", "playlist"):
        raise SpotifyError("kind must be album or playlist", 400, "bad_request")
    r = Req(
        query="spotify:%s:%s" % (kind, identifier),
        limit=max(1, min(limit, cfg.max_limit)),
        format=format,
        include_lyrics=include_lyrics,
    )
    async with Spotify(dc_of(request)) as sp:
        return await collect(sp, r)
