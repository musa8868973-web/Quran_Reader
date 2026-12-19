"""Audio URLs banana. Backend audio files serve nahi karta, sirf sahi link batata hai (bandwidth bachti hai)."""
import json
from functools import lru_cache

from .config import ROOT, settings

PATH = ROOT / "data" / "reciters.json"


@lru_cache(maxsize=1)
def _all() -> list:
    return json.loads(PATH.read_text(encoding="utf-8"))["reciters"]


def reciters() -> list:
    """verified=false wale reciters chhupa diye jate hain (scripts/check_audio.py set karta hai)."""
    return [r for r in _all() if r.get("verified") is not False]


def get(key: str) -> dict | None:
    return next((r for r in reciters() if r["key"] == key), None)


def public(r: dict) -> dict:
    return {"key": r["key"], "name": r["name"], "kind": r["kind"], "language": r["language"],
            "has_ayah_audio": bool(r.get("ayah")), "has_surah_audio": bool(r.get("surah"))}


def ayah_url(r: dict, surah: int, ayah: int, ayah_id: int) -> str | None:
    a = r.get("ayah")
    if not a:
        return None
    if a["provider"] == "everyayah":
        return f"{settings.everyayah_base}/{a['folder']}/{surah:03d}{ayah:03d}.mp3"
    if a["provider"] == "islamic_network":
        return f"{settings.islamic_network_base}/audio/{a['bitrate']}/{a['edition']}/{ayah_id}.mp3"
    return None


def surah_url(r: dict, surah: int) -> str | None:
    s = r.get("surah")
    if not s:
        return None
    if s["provider"] == "islamic_network":
        return f"{settings.islamic_network_base}/audio-surah/{s['bitrate']}/{s['edition']}/{surah}.mp3"
    return None
