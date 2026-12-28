"""Persistence constants and helpers for Cosmic Cleanup."""

from __future__ import annotations

from pathlib import Path

from .config import SAVE_SCHEMA_VERSION
from .paths import profiles_dir

SAVE_FILE_NAME = "save.json"
LEGACY_FILES = ("run_state.txt", "ship_upgrades.txt", "skills.txt", "run_stats.txt")


def profile_path(profile_index: int, root: str | Path | None = None) -> Path:
    base = Path(root) if root is not None else profiles_dir()
    return base / f"profile{profile_index + 1}"


def save_path(profile_index: int, root: str | Path | None = None) -> Path:
    return profile_path(profile_index, root) / SAVE_FILE_NAME
