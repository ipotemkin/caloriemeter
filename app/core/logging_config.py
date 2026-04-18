"""Application-wide logging setup."""

import logging
import sys

from app.core.config import get_settings


def configure_logging() -> None:
    """Set root level and ensure one clear stream handler."""

    settings = get_settings()
    env = (settings.app_env or "").lower()
    level = (
        logging.DEBUG
        if env in ("dev", "development", "debug")
        else logging.INFO
    )
    root = logging.getLogger()
    root.setLevel(level)
    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(level)
        fmt = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
        handler.setFormatter(logging.Formatter(fmt))
        root.addHandler(handler)
