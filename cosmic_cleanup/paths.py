"""Central filesystem paths for Cosmic Cleanup."""

from __future__ import annotations

import os
import sys
from pathlib import Path


if hasattr(sys, "_MEIPASS"):
    PROJECT_ROOT = Path(sys._MEIPASS)
    PACKAGE_DIR = PROJECT_ROOT / "cosmic_cleanup"
else:
    PACKAGE_DIR = Path(__file__).resolve().parent
    PROJECT_ROOT = PACKAGE_DIR.parent

ASSET_ROOT = PROJECT_ROOT / "assets"
IMAGE_DIR = ASSET_ROOT / "images"
SOUND_DIR = ASSET_ROOT / "audio" / "sfx"
MUSIC_DIR = ASSET_ROOT / "audio" / "music"


def data_dir() -> Path:
    """Return the runtime data directory for saves, settings, and logs."""
    configured = os.environ.get("COSMIC_CLEANUP_DATA_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    return (Path.cwd() / "data").resolve()


def profiles_dir() -> Path:
    return data_dir() / "profiles"


def log_dir() -> Path:
    return data_dir() / "logs"


def settings_file() -> Path:
    return data_dir() / "settings.json"
