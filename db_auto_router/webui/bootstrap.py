# -*- coding: utf-8 -*-
"""Environment bootstrap for desktop entry points."""
from __future__ import annotations

import os
from pathlib import Path

from db_auto_router.build_profile import load_build_profile
from db_auto_router.runtime_paths import application_base_dir


def get_build_mode():
    """Return the effective configuration mode for this executable."""
    mode = os.environ.get("MCP_CONFIG_MODE", "").strip().lower()
    if mode:
        return mode
    profile = load_build_profile()
    return profile.get("mode") if profile else None


def load_project_env(project_root=None):
    root = Path(project_root) if project_root else application_base_dir()
    env_path = root / ".env"
    loaded = False
    if env_path.exists():
        try:
            from dotenv import load_dotenv
        except ImportError:
            pass
        else:
            load_dotenv(env_path)
            loaded = True

    profile = load_build_profile()
    if profile:
        os.environ.setdefault("MCP_CONFIG_MODE", profile["mode"])
    return loaded
