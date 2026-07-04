"""Debug log (file-based, level-filtered).

Maps to Claude Code's utils/debug.ts.
Activated by DEBUG env or --debug flag.
"""
from __future__ import annotations
import logging
import os
from pathlib import Path

from .context import get_debug_dir


def is_debug_enabled() -> bool:
    raw = os.environ.get("DEBUG", "").strip().lower()
    return raw in ("1", "true", "yes", "on")


def setup_debug_logger(session_id: str) -> logging.Logger:
    """Create per-session debug logger writing to disk."""
    logger = logging.getLogger("king_stub")
    logger.setLevel(logging.DEBUG if is_debug_enabled() else logging.WARNING)
    # Prevent duplicate handlers if called multiple times
    if logger.handlers:
        return logger

    log_dir = get_debug_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_dir / f"{session_id}.log", encoding="utf-8")
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    )
    logger.addHandler(handler)
    return logger
