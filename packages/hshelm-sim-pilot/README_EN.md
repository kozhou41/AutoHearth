# hshelm-sim-pilot

[简体中文](README.md) · **English**

AGPL-3.0 HearthPilot & FasterStone offline simulation, neural-search inference, and local model training package.

## Core Modules

- `planner.py` / `advisor.py` / `deck_utils.py`: Wraps `.NET 10` `Experiment.dll` and PyTorch `AutoStoneNet` for live match inference, read-only AI hints, cosmetic hero-skin normalization, and 30-card deckstring utilities.
- `training_service.py` / `training_worker.py`: ExIt online self-play & offline rollout training orchestration, round-level Pause/Resume, dual learning-curve sampling, mirrored same-seed paired evaluation (`opp_model`), and model repository management.
- `custom_pilot_manager.py` / `portable_model.py`: Isolated `.zip` / Git custom HearthPilot engine import, auto-build & one-click switching, plus zero-code portable `.pt2` model export and loading.
- `strategy.py` / `trainer.py`: Canonical `StrategyProvider` and `TrainerProvider` adapters.
- `hardware.py` / `dll_guard.py` / `upstream_sync.py`: CUDA / Metal MPS / CPU probing & pre-flight verification, C# source SHA-256 stale-DLL rebuild guard, and upstream patch management.
- `dotnet/HsHelmSimHost.csproj` & `sim_env.py`: Zero-patch `.NET 10` FasterStone simulator host exposing `HearthstoneSimEnv` (`reset`/`step`) for arbitrary Python strategies.
- `vendor/HearthPilot/`: Clean upstream [`AmazingAmbudance/HearthPilot`](https://github.com/AmazingAmbudance/HearthPilot) Git Submodule.
