"""Application settings.

Every setting is optional. Values come from environment variables or from
``backend/.env`` (simple KEY=VALUE lines). No API keys are required.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
APP_VERSION = "0.1.0"


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(BACKEND_DIR / ".env")


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _bool(name: str, default: bool) -> bool:
    return _env(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    host: str = field(default_factory=lambda: _env("BH_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(_env("BH_PORT", "8000")))
    db_path: Path = field(
        default_factory=lambda: (BACKEND_DIR / _env("BH_DB_PATH", "../data/backlink_hunter.db")).resolve()
    )
    contact: str = field(default_factory=lambda: _env("BH_CONTACT", ""))
    per_host_delay: float = field(default_factory=lambda: max(1.0, float(_env("BH_PER_HOST_DELAY", "3"))))
    max_concurrency: int = field(default_factory=lambda: max(1, min(16, int(_env("BH_MAX_CONCURRENCY", "4")))))
    max_pages_per_domain: int = field(default_factory=lambda: max(1, int(_env("BH_MAX_PAGES_PER_DOMAIN", "15"))))
    request_timeout: float = field(default_factory=lambda: float(_env("BH_REQUEST_TIMEOUT", "15")))
    max_response_bytes: int = 3_000_000
    use_playwright: bool = field(default_factory=lambda: _bool("BH_USE_PLAYWRIGHT", False))
    monitor_hour: int = field(default_factory=lambda: int(_env("BH_MONITOR_HOUR", "9")))
    small_batch_limit: int = 5

    @property
    def data_dir(self) -> Path:
        return self.db_path.parent

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path.as_posix()}"

    @property
    def user_agent(self) -> str:
        contact = f"; contact: {self.contact}" if self.contact else ""
        return (
            f"BacklinkHunter/{APP_VERSION} (personal SEO research crawler; "
            f"respects robots.txt{contact})"
        )


settings = Settings()
