#!/usr/bin/env python3
"""Reciters ke audio links check karta hai (HEAD request) aur chahe to reciters.json update karta hai.

    python scripts/check_audio.py            # sirf report
    python scripts/check_audio.py --write    # verified=true/false likh do (false wale API se chhup jate hain)

Sirf HTTP 404/410 jaise jawab par reciter ko false mark kiya jata hai. Network error ho to
verified null hi rehta hai (galti se sab reciters na hat jayein).
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import audio  # noqa: E402

SAMPLES = [(1, 1, 1), (112, 1, 6222)]  # (surah, ayah, global id)


def probe(url: str) -> tuple[str, str]:
    """('ok'|'missing'|'error', detail)"""
    for method, headers in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": "quran-backend-check/1.0", **headers})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return "ok", f"{r.status} {r.headers.get('Content-Type', '')}"
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return "missing", str(e.code)
            if method == "HEAD" and e.code in (403, 405, 501):
                continue
            return "error", str(e.code)
        except Exception as e:  # noqa: BLE001
            return "error", type(e).__name__
    return "error", "unsupported"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    cfg = json.loads(audio.PATH.read_text(encoding="utf-8"))
    for r in cfg["reciters"]:
        urls = [audio.ayah_url(r, s, a, i) for s, a, i in SAMPLES] + [audio.surah_url(r, 112)]
        results = [probe(u) for u in urls if u]
        for u, (st, d) in zip([u for u in urls if u], results):
            print(f"  [{st:7}] {d:28} {u}")
        states = {st for st, _ in results}
        r["verified"] = False if "missing" in states else True if states == {"ok"} else None
        print(f"{r['key']:14} -> verified={r['verified']}\n")
    if args.write:
        audio.PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("reciters.json updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
