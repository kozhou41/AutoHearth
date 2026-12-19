"""Workspace, HearthPilot submodule, and dotnet SDK path resolvers."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Optional


def resolve_workspace_roots() -> tuple[Path, Path, Path]:
    """Return `(PROJECT_ROOT, ARRIVER_ROOT, DEFAULT_PILOT_ROOT)`.

    Works identically across:
    - Development monorepo (`packages/hshelm-sim-pilot/src/...`)
    - Packaged Electron `runtime-workspace`
    - Standalone installs via `HSHELM_PROJECT_ROOT` / `HSHELM_PILOT_DIR`
    """
    env_proj = os.environ.get("HSHELM_PROJECT_ROOT", "").strip()
    project_root: Optional[Path] = Path(env_proj).expanduser().resolve() if env_proj else None

    if project_root is None:
        here = Path(__file__).resolve()
        for parent in here.parents:
            if (parent / "HearthPilot").is_dir() or (parent / "hslegend-arriver").is_dir():
                project_root = parent
                break
    if project_root is None:
        project_root = Path.cwd().resolve()

    arriver_root = project_root / "hslegend-arriver"
    if not arriver_root.is_dir() and (project_root / "arriver").is_dir():
        arriver_root = project_root / "arriver"

    env_pilot = os.environ.get("HSHELM_PILOT_DIR", "").strip()
    if env_pilot:
        pilot_root = Path(env_pilot).expanduser().resolve()
    elif (project_root / "HearthPilot").is_dir():
        pilot_root = project_root / "HearthPilot"
    elif (project_root / "hearthpilot").is_dir():
        pilot_root = project_root / "hearthpilot"
    else:
        pilot_root = project_root / "HearthPilot"

    return project_root, arriver_root, pilot_root


def resolve_dotnet_cli() -> Optional[str]:
    """Locate the `dotnet` CLI across PATH, DOTNET_ROOT, and `~/.dotnet`."""
    found = shutil.which("dotnet")
    if found:
        return found
    candidates: list[Path] = []
    dotnet_root = os.environ.get("DOTNET_ROOT", "").strip()
    if dotnet_root:
        candidates.append(Path(dotnet_root) / ("dotnet.exe" if os.name == "nt" else "dotnet"))
    candidates.append(Path.home() / ".dotnet" / ("dotnet.exe" if os.name == "nt" else "dotnet"))
    candidates.append(Path("/usr/local/share/dotnet/dotnet"))
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return None
