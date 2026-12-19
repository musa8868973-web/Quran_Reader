"""Saari settings environment variables se aati hain (.env.example dekho)."""
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _list(name: str, default: str = "") -> list[str]:
    return [s.strip() for s in os.getenv(name, default).split(",") if s.strip()]


@dataclass
class Settings:
    port: int
    cors_origins: list
    cors_origin_regex: str
    site_url: str
    surah_url_pattern: str
    juz_url_pattern: str
    db_path: str
    data_dir: str
    rate_limit_per_min: int
    search_limit_per_min: int
    max_search_limit: int
    default_tz: str
    enable_docs: bool
    trust_proxy: bool
    proxy_hops: int
    everyayah_base: str
    islamic_network_base: str
    contact_to: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_pass: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            port=_int("PORT", 8000),
            cors_origins=_list("CORS_ORIGINS"),
            cors_origin_regex=os.getenv("CORS_ORIGIN_REGEX", ""),
            site_url=os.getenv("SITE_URL", "http://localhost:5173").rstrip("/"),
            surah_url_pattern=os.getenv("SURAH_URL_PATTERN", "/surah/{n}"),
            juz_url_pattern=os.getenv("JUZ_URL_PATTERN", "/juz/{n}"),
            db_path=os.getenv("DB_PATH", str(ROOT / "data" / "quran.db")),
            data_dir=os.getenv("DATA_DIR", str(ROOT / "data" / "runtime")),
            rate_limit_per_min=_int("RATE_LIMIT_PER_MIN", 240),
            search_limit_per_min=_int("SEARCH_LIMIT_PER_MIN", 40),
            max_search_limit=_int("MAX_SEARCH_LIMIT", 50),
            default_tz=os.getenv("DEFAULT_TZ", "Asia/Karachi"),
            enable_docs=_bool("ENABLE_DOCS", False),
            trust_proxy=_bool("TRUST_PROXY", True),
            proxy_hops=max(1, _int("PROXY_HOPS", 1)),
            everyayah_base=os.getenv("EVERYAYAH_BASE", "https://everyayah.com/data").rstrip("/"),
            islamic_network_base=os.getenv("ISLAMIC_NETWORK_BASE", "https://cdn.islamic.network/quran").rstrip("/"),
            contact_to=os.getenv("CONTACT_TO", ""),
            smtp_host=os.getenv("SMTP_HOST", ""),
            smtp_port=_int("SMTP_PORT", 587),
            smtp_user=os.getenv("SMTP_USER", ""),
            smtp_pass=os.getenv("SMTP_PASS", ""),
        )


settings = Settings.from_env()
