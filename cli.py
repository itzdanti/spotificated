import argparse
import asyncio
import json
import sys

from backend.config import cfg
from backend.main import Req, collect, lrc, plain
from backend.spotify import Spotify, SpotifyError


async def run(args):
    req = Req(
        query=args.query,
        limit=args.limit,
        format=args.format,
        include_lyrics=not args.no_lyrics,
    )
    async with Spotify() as sp:
        res = await collect(sp, req)

    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return

    for t in res["tracks"]:
        who = ", ".join(t.get("artists") or [])
        print("%s - %s" % (who, t.get("name")))
        lyr = t.get("lyrics")
        if not lyr:
            print("  (%s)" % (t.get("error") or "no lyrics"))
            continue
        print(lrc(lyr) if args.format == "lrc" else plain(lyr))
        print()


def main():
    p = argparse.ArgumentParser(prog="spotificated")
    p.add_argument("query", help="spotify url, uri, id, or search text")
    p.add_argument("-n", "--limit", type=int, default=cfg.default_limit)
    p.add_argument("-f", "--format", choices=["json", "lrc", "text"], default="text")
    p.add_argument("--json", action="store_true", help="dump the whole response")
    p.add_argument("--no-lyrics", action="store_true", help="metadata only")
    args = p.parse_args()
    try:
        asyncio.run(run(args))
    except SpotifyError as e:
        print(e.message, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
