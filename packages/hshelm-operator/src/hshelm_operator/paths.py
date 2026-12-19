"""Centralized workspace and runtime directory resolution for `hshelm-operator`."""

from __future__ import annotations

import os
from pathlib import Path


def resolve_project_root() -> Path:
    """Resolve the repository or packaged `runtime-workspace` root."""
    env_proj = os.environ.get("HSHELM_PROJECT_ROOT", "").strip()
    if env_proj:
        return Path(env_proj).expanduser().resolve()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "hslegend-arriver").is_dir() or (parent / "HearthPilot").is_dir():
            return parent
    return Path.cwd().resolve()


def resolve_runtime_dir() -> Path:
    """Resolve the runtime state/assets directory (`hslegend-arriver/` or `HSHELM_HOME`)."""
    env_home = os.environ.get("HSHELM_HOME", "").strip()
    if env_home:
        return Path(env_home).expanduser().resolve()
    proj = resolve_project_root()
    for name in ("hslegend-arriver", "arriver"):
        cand = proj / name
        if cand.is_dir():
            return cand
    return proj
