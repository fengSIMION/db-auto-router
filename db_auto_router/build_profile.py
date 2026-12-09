# -*- coding: utf-8 -*-
"""Sanitized build profile embedded into frozen DataPilot executables."""
from __future__ import annotations

import json
import sys

from db_auto_router.runtime_paths import resource_dir

_PROFILE_NAME = "datapilot-build-profile.json"


def load_build_profile():
    """Return the bundled build profile, or None in source mode."""
    if not getattr(sys, "frozen", False):
        return None
    path = resource_dir() / _PROFILE_NAME
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("mode") not in ("sqlite", "mysql"):
        return None
    return data
