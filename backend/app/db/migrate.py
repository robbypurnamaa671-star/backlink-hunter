"""Apply database migrations automatically at startup."""
from __future__ import annotations

from alembic import command
from alembic.config import Config

from app.config import BACKEND_DIR


def upgrade_to_head() -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
