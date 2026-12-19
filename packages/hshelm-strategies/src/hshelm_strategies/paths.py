"""Workspace and runtime path resolution for `hshelm-strategies`."""

from __future__ import annotations

import os
from pathlib import Path


def resolve_project_root() -> Path:
    env_root = os.environ.get("HSHELM_PROJECT_ROOT", "").strip()
    if env_root:
        return Path(env_root).expanduser().resolve()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "hslegend-arriver").is_dir() or (parent / "HearthPilot").is_dir():
            return parent
    return Path.cwd().resolve()


def resolve_runtime_root() -> Path:
    """Resolve the runtime working dir (typically `hslegend-arriver/` or `HSHELM_HOME`)."""
    env_home = os.environ.get("HSHELM_HOME", "").strip()
    if env_home:
        return Path(env_home).expanduser().resolve()
    proj = resolve_project_root()
    arr = proj / "hslegend-arriver"
    if arr.is_dir():
        return arr
    return proj
