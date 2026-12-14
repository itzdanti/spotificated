import asyncio
import base64
import hashlib
import hmac
import json
import re
import struct
import time
from email.utils import parsedate_to_datetime

import httpx

from .config import cfg

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

SECRETS = {
    "59": [123, 105, 79, 70, 110, 59, 52, 125, 60, 49, 80, 70, 89, 75, 80, 86, 63, 53, 123, 37, 117, 49, 52, 93, 77, 62, 47, 86, 48, 104, 68, 72],
    "60": [79, 109, 69, 123, 90, 65, 46, 74, 94, 34, 58, 48, 70, 71, 92, 85, 122, 63, 91, 64, 87, 87],
    "61": [44, 55, 47, 42, 70, 40, 34, 114, 76, 74, 50, 111, 120, 97, 75, 76, 94, 102, 43, 69, 49, 120, 118, 80, 64, 78],
}

PF_URL = "https://api-partner.spotify.com/pathfinder/v1/query"
PF_HASH_RE = re.compile(r"""['"](\w+)['"]\s*,\s*['"]query['"]\s*,\s*['"]([0-9a-f]{64})['"]""")

PF_HASHES = {
    "searchTracks": "b02683192a98dde7966b5e6655a79eeb62713eab703eda9902c932818dd52751",
    "getAlbum": "0b6ce3511e1b02e4a40fa95440f992acbe85080eb308af9194322d708fc1914f",
    "fetchPlaylist": "9d10e82a075b6d371a5a8161fc8b1b802ca55971d52bb79d127a0251a432c57e",
    "getTrack": "e7b1bf4e95cb3d733d48b442f93006e9712fd504e8b88d7a82e6e3bac9306a6b",
}

_web = {}
_app = None
_weblock = asyncio.Lock()
_applock = asyncio.Lock()
_secrets = None
_secrets_at = 0.0
_secretslock = asyncio.Lock()
_pfhashes = None
_pfhashes_at = 0.0
_pfhashes_lock = asyncio.Lock()


class SpotifyError(Exception):
    def __init__(self, msg, status=502, code="spotify_error"):
        super().__init__(msg)
        self.message = msg
        self.status_code = status
        self.code = code


def cipher_secret(cipher):
    t = [b ^ ((i % 33) + 9) for i, b in enumerate(cipher)]
    j = "".join(str(n) for n in t)
    return base64.b32encode(bytes.fromhex(j.encode().hex())).decode().rstrip("=")


def totp(version, secrets, at):
    cipher = secrets.get(str(version))
    if not cipher:
        raise KeyError(version)
    sec = cipher_secret(cipher)
    key = base64.b32decode(sec + "=" * (-len(sec) % 8))
    d = hmac.new(key, struct.pack(">Q", int(at) // 30), hashlib.sha1).digest()
    o = d[-1] & 15
    n = (struct.unpack(">I", d[o:o + 4])[0] & 0x7FFFFFFF) % 1000000
    return "%06d" % n


def pick_ver(secrets, override):
    if not secrets:
        return str(override or 0)
    if override and str(override) in secrets:
        return str(override)
    return str(max(int(k) for k in secrets))


async def get_secrets():
    global _secrets, _secrets_at
    if _secrets and time.time() - _secrets_at < cfg.secrets_ttl:
        return _secrets
    async with _secretslock:
        if _secrets and time.time() - _secrets_at < cfg.secrets_ttl:
            return _secrets
        if cfg.secrets_url:
            try:
                async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as c:
                    r = await c.get(cfg.secrets_url)
                    r.raise_for_status()
                    data = r.json()
                out = {}
                if isinstance(data, dict):
                    for k, v in data.items():
                        if isinstance(v, (list, tuple)) and v:
                            try:
                                out[str(k)] = [int(x) for x in v]
                            except (TypeError, ValueError):
                                pass
                if out:
                    _secrets = out
                    _secrets_at = time.time()
            except (httpx.HTTPError, ValueError):
                pass
    return _secrets or dict(SECRETS)


def pick_img(sources):
    if not isinstance(sources, list):
        return None
    best = None
    for s in sources:
        if not isinstance(s, dict) or not s.get("url"):
            continue
        h = s.get("height") or 0
        if best is None or h < best[0]:
            best = (h, s["url"])
    return best[1] if best else None


def names(artists):
    out = []
    for a in ((artists or {}).get("items") or []):
        n = ((a or {}).get("profile") or {}).get("name")
        if n:
            out.append(n)
    return out


def artist_names(d):
    out = []
    for key in ("artists", "firstArtist", "otherArtists"):
        for n in names(d.get(key)):
            if n not in out:
                out.append(n)
    return out


def rid(uri):
    return uri.split(":")[-1] if uri else None


def pf_track(d):
    d = d or {}
    tid = d.get("id") or rid(d.get("uri"))
    al = d.get("albumOfTrack") or {}
    alid = al.get("id") or rid(al.get("uri"))
    dur = d.get("duration") or d.get("trackDuration") or {}
    return {
        "id": tid,
        "name": d.get("name"),
        "artists": artist_names(d),
        "album": al.get("name"),
        "albumId": alid,
        "durationMs": dur.get("totalMilliseconds"),
        "explicit": (d.get("contentRating") or {}).get("label") == "EXPLICIT",
        "trackNumber": d.get("trackNumber"),
        "url": "https://open.spotify.com/track/%s" % tid if tid else None,
        "image": pick_img((al.get("coverArt") or {}).get("sources")),
    }


def slim(raw):
    raw = raw or {}
    al = raw.get("album") or {}
    return {
        "id": raw.get("id"),
        "name": raw.get("name"),
        "artists": [a.get("name") for a in (raw.get("artists") or []) if a.get("name")],
        "album": al.get("name"),
        "albumId": al.get("id"),
        "durationMs": raw.get("duration_ms"),
        "explicit": raw.get("explicit"),
        "trackNumber": raw.get("track_number"),
        "url": (raw.get("external_urls") or {}).get("spotify"),
        "image": pick_img(al.get("images")),
    }


class Spotify:
    def __init__(self, sp_dc=None):
        self.dc = (sp_dc or cfg.sp_dc or "").strip() or None
        self.mode = self._mode()
        self.http = httpx.AsyncClient(
            timeout=httpx.Timeout(25.0),
            follow_redirects=True,
            headers={"User-Agent": UA},
        )

    def _mode(self):
        if cfg.auth_mode == "app":
            return "app"
        if cfg.auth_mode == "cookies":
            return "cookies"
        if self.dc:
            return "cookies"
        if cfg.has_app:
            return "app"
        return None

    @property
    def use_app(self):
        return self.mode == "app"

    def _need_catalog(self):
        if self.mode is None:
            raise SpotifyError(
                "no credentials for catalog lookups, set SP_DC, or SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET",
                503,
                "no_credentials",
            )

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        await self.http.aclose()

    async def _stime(self):
        try:
            r = await self.http.get("https://open.spotify.com/api/server-time")
            if r.status_code == 200:
                d = r.json()
                v = d.get("serverTime") or d.get("server_time")
                if v:
                    return int(v)
        except (httpx.HTTPError, ValueError):
            pass
        try:
            r = await self.http.head("https://open.spotify.com/")
            h = r.headers.get("date")
            if h:
                return int(parsedate_to_datetime(h).timestamp())
        except (httpx.HTTPError, ValueError, TypeError):
            pass
        return int(time.time())

    async def _fetch_web(self, dc):
        st = await self._stime()
        secrets = await get_secrets()
        ver = pick_ver(secrets, cfg.totp_ver)
        otp = totp(ver, secrets, st)
        params = {
            "reason": "transport",
            "productType": "web-player",
            "totp": otp,
            "totpServer": otp,
            "totpVer": ver,
        }
        if int(ver) < 10:
            stamp = time.strftime("%Y-%m-%d", time.gmtime(st))
            params["sTime"] = st
            params["cTime"] = int(time.time())
            params["buildDate"] = stamp
            params["buildVer"] = "web-player_%s_%s_%s" % (
                stamp,
                st * 1000,
                int(time.time() * 1000) % 100000000,
            )
        try:
            r = await self.http.get(
                "https://open.spotify.com/api/token",
                params=params,
                headers={
                    "App-Platform": "WebPlayer",
                    "Accept": "application/json",
                    "Referer": "https://open.spotify.com/",
                    "Cookie": "sp_dc=" + dc,
                },
            )
        except httpx.HTTPError as e:
            raise SpotifyError("cant reach spotify token endpoint: %s" % e, 502, "token_network")
        if r.status_code != 200:
            raise SpotifyError(
                "spotify refused the token request (%s), sp_dc probably expired or the totp secret rotated" % r.status_code,
                401 if r.status_code in (401, 403) else 502,
                "token_refused",
            )
        d = r.json()
        if not d.get("accessToken") or d.get("isAnonymous"):
            raise SpotifyError(
                "sp_dc is not valid, spotify handed back an anonymous token",
                401,
                "cookie_invalid",
            )
        return d

    async def ensure_token(self, dc=None):
        dc = (dc or self.dc or "").strip()
        if not dc:
            raise SpotifyError("no sp_dc configured, set SP_DC or send an X-Sp-Dc header", 401, "no_cookie")
        c = _web.get(dc)
        if c and c[1] - 60 > time.time():
            return c[0]
        async with _weblock:
            c = _web.get(dc)
            if c and c[1] - 60 > time.time():
                return c[0]
            d = await self._fetch_web(dc)
            tok = d["accessToken"]
            exp = d.get("accessTokenExpirationTimestampMs")
            _web[dc] = (tok, int(exp) / 1000.0 if exp else time.time() + 3000)
            return tok

    async def _apptoken(self):
        global _app
        if self.mode != "app":
            raise SpotifyError("catalog lookups need SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET", 500, "no_client_credentials")
        if _app and _app[1] - 60 > time.time():
            return _app[0]
        async with _applock:
            if _app and _app[1] - 60 > time.time():
                return _app[0]
            try:
                r = await self.http.post(
                    "https://accounts.spotify.com/api/token",
                    data={"grant_type": "client_credentials"},
                    auth=(cfg.client_id, cfg.client_secret),
                )
            except httpx.HTTPError as e:
                raise SpotifyError("cant reach spotify accounts: %s" % e, 502, "catalog_network")
            if r.status_code != 200:
                raise SpotifyError("spotify rejected SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET", 502, "catalog_auth_failed")
            d = r.json()
            tok = d.get("access_token")
            if not tok:
                raise SpotifyError("spotify gave no catalog token", 502, "catalog_auth_failed")
            _app = (tok, time.time() + int(d.get("expires_in", 3600)))
            return tok

    async def lyrics(self, tid, dc=None):
        tid = (tid or "").strip()
        if not tid:
            raise SpotifyError("missing track id", 400, "bad_request")
        tok = await self.ensure_token(dc)
        if cfg.delay:
            await asyncio.sleep(cfg.delay)
        headers = {
            "App-Platform": "WebPlayer",
            "Authorization": "Bearer " + tok,
            "Accept": "application/json",
        }
        if cfg.client_token:
            headers["Client-Token"] = cfg.client_token
        try:
            r = await self.http.get(
                "https://spclient.wg.spotify.com/color-lyrics/v2/track/" + tid,
                params={"format": "json", "market": "from_token", "vocalRemoval": "false"},
                headers=headers,
            )
        except httpx.HTTPError as e:
            raise SpotifyError("cant reach spotify lyrics: %s" % e, 502, "lyrics_network")
        if r.status_code == 404:
            return None
        if r.status_code in (401, 403):
            raise SpotifyError("spotify rejected the lyrics request, sp_dc may be expired or lyrics are blocked", 502, "lyrics_unauthorized")
        if r.status_code == 429:
            raise SpotifyError("spotify is rate limiting lyrics", 429, "rate_limited")
        if r.status_code >= 400:
            raise SpotifyError("spotify lyrics error (%s)" % r.status_code, 502, "lyrics_error")
        if not r.text or not r.text.strip():
            return None
        try:
            d = r.json()
        except ValueError:
            return None
        lyr = d.get("lyrics")
        if not lyr or not lyr.get("lines"):
            return None
        return lyr

    async def _pf_hashes(self, force=False):
        global _pfhashes, _pfhashes_at
        if _pfhashes and not force and time.time() - _pfhashes_at < 21600:
            return _pfhashes
        async with _pfhashes_lock:
            if _pfhashes and not force and time.time() - _pfhashes_at < 21600:
                return _pfhashes
            if force or not _pfhashes:
                got = dict(PF_HASHES)
                try:
                    html = (await self.http.get("https://open.spotify.com/")).text
                    urls = set(re.findall(r"https://open\.spotifycdn\.com/cdn/build/web-player/[^\"' ]+\.js", html))
                    for u in urls:
                        js = (await self.http.get(u)).text
                        for op, h in PF_HASH_RE.findall(js):
                            got[op] = h
                except (httpx.HTTPError, ValueError):
                    pass
                _pfhashes = got
                _pfhashes_at = time.time()
            return _pfhashes

    async def _pfcall(self, op, variables, tok=None):
        tok = tok or await self.ensure_token()
        hashes = await self._pf_hashes()
        h = hashes.get(op)
        if not h:
            raise SpotifyError("no graphql hash for %s" % op, 500, "pf_hash")
        headers = {
            "Authorization": "Bearer " + tok,
            "App-Platform": "WebPlayer",
            "Accept": "application/json",
            "Referer": "https://open.spotify.com/",
        }
        if cfg.client_token:
            headers["Client-Token"] = cfg.client_token
        for attempt in (0, 1):
            try:
                r = await self.http.get(
                    PF_URL,
                    params={
                        "operationName": op,
                        "variables": json.dumps(variables),
                        "extensions": json.dumps({"persistedQuery": {"version": 1, "sha256Hash": h}}),
                    },
                    headers=headers,
                )
            except httpx.HTTPError as e:
                raise SpotifyError("cant reach spotify graphql: %s" % e, 502, "pf_network")
            if r.status_code in (401, 403):
                raise SpotifyError("spotify rejected the graphql request, sp_dc may be stale", 502, "pf_unauthorized")
            if r.status_code == 429:
                raise SpotifyError("spotify is rate limiting", 429, "rate_limited")
            if r.status_code != 200:
                raise SpotifyError("spotify graphql error (%s)" % r.status_code, 502, "pf_error")
            d = r.json()
            errs = d.get("errors")
            if errs:
                if attempt == 0:
                    hashes = await self._pf_hashes(force=True)
                    h = hashes.get(op) or h
                    continue
                raise SpotifyError("spotify graphql said: %s" % str(errs)[:180], 502, "pf_errors")
            return d.get("data") or {}

    async def search(self, term, limit=5):
        n = max(1, min(limit, 50))
        self._need_catalog()
        if self.use_app:
            tok = await self._apptoken()
            d = await self._get("/search", tok, {"q": term, "type": "track", "limit": n, "market": cfg.market})
            items = (d.get("tracks") or {}).get("items") or []
            return [slim(x) for x in items if x]
        data = await self._pfcall("searchTracks", {"searchTerm": term, "offset": 0, "limit": n, "numberOfTopResults": n, "includeAudiobooks": False})
        items = ((data.get("searchV2") or {}).get("tracksV2") or {}).get("items") or []
        out = []
        for it in items:
            d = ((it or {}).get("item") or {}).get("data")
            if d:
                out.append(pf_track(d))
        return out

    async def track(self, tid):
        self._need_catalog()
        if self.use_app:
            tok = await self._apptoken()
            return slim(await self._get("/tracks/" + tid, tok, {"market": cfg.market}))
        data = await self._pfcall("getTrack", {"uri": "spotify:track:" + tid})
        return pf_track(data.get("trackUnion") or {})

    async def album(self, aid, limit):
        self._need_catalog()
        if self.use_app:
            return await self._album_v1(aid, limit)
        return await self._album_pf(aid, limit)

    async def _album_pf(self, aid, limit):
        uri = "spotify:album:" + aid
        size = min(50, limit)
        data = await self._pfcall("getAlbum", {"uri": uri, "locale": "", "offset": 0, "limit": size, "includePrerelease": True})
        au = data.get("albumUnion") or {}
        img = pick_img((au.get("coverArt") or {}).get("sources"))
        meta = {
            "kind": "album",
            "id": rid(au.get("uri")) or aid,
            "name": au.get("name"),
            "owner": ", ".join(names(au.get("artists"))),
            "image": img,
            "total": (au.get("tracksV2") or {}).get("totalCount"),
            "url": "https://open.spotify.com/album/" + aid,
        }
        out = []
        off = 0
        while True:
            items = (au.get("tracksV2") or {}).get("items") or []
            if not items:
                break
            for it in items:
                t = (it or {}).get("track")
                if not t:
                    continue
                tr = pf_track(t)
                if not tr.get("album"):
                    tr["album"] = au.get("name")
                    tr["albumId"] = aid
                    tr["image"] = img
                out.append(tr)
                if len(out) >= limit:
                    break
            off += len(items)
            if len(out) >= limit or off >= (meta.get("total") or 0) or len(items) < size:
                break
            data = await self._pfcall("getAlbum", {"uri": uri, "locale": "", "offset": off, "limit": min(50, limit - len(out)), "includePrerelease": True})
            au = data.get("albumUnion") or {}
        return meta, out[:limit]

    async def playlist(self, pid, limit):
        self._need_catalog()
        if self.use_app:
            return await self._playlist_v1(pid, limit)
        return await self._playlist_pf(pid, limit)

    async def _playlist_pf(self, pid, limit):
        uri = "spotify:playlist:" + pid
        size = min(100, limit)
        data = await self._pfcall("fetchPlaylist", {"uri": uri, "offset": 0, "limit": size, "enableWatchFeedEntrypoint": False})
        pv = data.get("playlistV2") or {}
        owner = (pv.get("ownerV2") or {}).get("data") or {}
        imgs = (pv.get("images") or {}).get("items") or []
        meta = {
            "kind": "playlist",
            "id": rid(pv.get("uri")) or pid,
            "name": pv.get("name"),
            "owner": owner.get("name") or owner.get("displayName") or owner.get("username"),
            "image": pick_img((imgs[0] or {}).get("sources")) if imgs else None,
            "total": (pv.get("content") or {}).get("totalCount"),
            "url": "https://open.spotify.com/playlist/" + pid,
        }
        out = []
        off = 0
        while True:
            items = (pv.get("content") or {}).get("items") or []
            if not items:
                break
            for e in items:
                d = ((e or {}).get("itemV2") or {}).get("data")
                if not d:
                    continue
                if d.get("__typename") and d.get("__typename") != "Track":
                    continue
                out.append(pf_track(d))
                if len(out) >= limit:
                    break
            off += len(items)
            if len(out) >= limit or off >= (meta.get("total") or 0) or len(items) < size:
                break
            data = await self._pfcall("fetchPlaylist", {"uri": uri, "offset": off, "limit": min(100, limit - len(out)), "enableWatchFeedEntrypoint": False})
            pv = data.get("playlistV2") or {}
        return meta, out[:limit]

    async def _get(self, path, tok, params=None):
        try:
            r = await self.http.get("https://api.spotify.com/v1" + path, headers={"Authorization": "Bearer " + tok}, params=params or {})
        except httpx.HTTPError as e:
            raise SpotifyError("cant reach spotify catalog: %s" % e, 502, "catalog_network")
        if r.status_code == 401:
            raise SpotifyError("spotify rejected the catalog token, set SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET", 502, "catalog_unauthorized")
        if r.status_code == 403:
            raise SpotifyError("spotify refused that catalog request (403)", 502, "catalog_forbidden")
        if r.status_code == 404:
            raise SpotifyError("that spotify item does not exist", 404, "not_found")
        if r.status_code == 429:
            raise SpotifyError("spotify is rate limiting the catalog api", 429, "rate_limited")
        if r.status_code >= 400:
            raise SpotifyError("spotify catalog error (%s)" % r.status_code, 502, "catalog_error")
        return r.json()

    async def _album_v1(self, aid, limit):
        tok = await self._apptoken()
        a = await self._get("/albums/" + aid, tok, {"market": cfg.market})
        meta = {
            "kind": "album",
            "id": a.get("id"),
            "name": a.get("name"),
            "owner": ", ".join(x.get("name", "") for x in (a.get("artists") or [])),
            "image": pick_img(a.get("images")),
            "total": a.get("total_tracks"),
            "url": (a.get("external_urls") or {}).get("spotify"),
        }
        stub = {"name": a.get("name"), "id": a.get("id"), "images": a.get("images")}
        out = []
        off = 0
        while len(out) < limit:
            size = min(50, limit - len(out))
            page = await self._get("/albums/%s/tracks" % aid, tok, {"limit": size, "offset": off, "market": cfg.market})
            items = page.get("items") or []
            if not items:
                break
            for it in items:
                it = dict(it)
                it.setdefault("album", stub)
                out.append(slim(it))
            off += len(items)
            if not page.get("next") or len(items) < size:
                break
        return meta, out[:limit]

    async def _plpage(self, pid, tok, off, limit):
        p = {"limit": limit, "offset": off, "market": cfg.market}
        try:
            return await self._get("/playlists/%s/items" % pid, tok, p)
        except SpotifyError as e:
            if e.code in ("not_found", "catalog_error"):
                return await self._get("/playlists/%s/tracks" % pid, tok, p)
            raise

    async def _playlist_v1(self, pid, limit):
        tok = await self._apptoken()
        d = await self._get(
            "/playlists/" + pid,
            tok,
            {"market": cfg.market, "fields": "id,name,owner.display_name,images,tracks.total,external_urls"},
        )
        meta = {
            "kind": "playlist",
            "id": d.get("id"),
            "name": d.get("name"),
            "owner": (d.get("owner") or {}).get("display_name"),
            "image": pick_img(d.get("images")),
            "total": (d.get("tracks") or {}).get("total"),
            "url": (d.get("external_urls") or {}).get("spotify"),
        }
        out = []
        off = 0
        while len(out) < limit:
            size = min(100, limit - len(out))
            page = await self._plpage(pid, tok, off, size)
            items = page.get("items") or []
            if not items:
                break
            for e in items:
                t = e.get("track") or e.get("item")
                if not t or not t.get("id"):
                    continue
                if t.get("type") and t["type"] != "track":
                    continue
                out.append(slim(t))
            off += len(items)
            if not page.get("next"):
                break
        return meta, out[:limit]
