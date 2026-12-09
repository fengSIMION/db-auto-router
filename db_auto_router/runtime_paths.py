# -*- coding: utf-8 -*-
"""Runtime paths for source checkout and frozen DataPilot executable."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def launcher_path() -> Path:
    """Return the user-facing EXE path, including when running from cache."""
    if getattr(sys, "frozen", False):
        override = os.environ.get("DATAPILOT_LAUNCHER_PATH", "").strip()
        if override:
            return Path(override).expanduser().resolve()
        return Path(sys.executable).resolve()
    return Path(sys.executable).resolve()


def application_base_dir() -> Path:
    """Directory for writable config, database and audit files."""
    if getattr(sys, "frozen", False):
        override = os.environ.get("DATAPILOT_APP_BASE_DIR", "").strip()
        if override:
            return Path(override).expanduser().resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def resource_dir() -> Path:
    """Directory containing bundled read-only resources."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return Path(__file__).resolve().parents[1]
