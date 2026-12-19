# hshelm-sim-pilot

AGPL-3.0 HearthPilot & FasterStone simulation, inference, and training package:

- `planner.py` / `advisor.py` / `deck_utils.py`: Real migrated HearthPilot `.NET 10 Experiment.dll` + PyTorch `AutoStoneNet` live match inference and deckstring tooling.
- `training_service.py` / `training_worker.py`: Real migrated ExIt self-play training, round-level Pause/Resume, Dual Learning Curve sampling, paired evaluation (`opp_model`), and model repository management.
- `strategy.py` / `trainer.py`: Canonical `StrategyProvider` and `TrainerProvider` adapters wrapping the real engine.
- `hardware.py` / `dll_guard.py` / `upstream_sync.py`: CUDA/MPS/CPU probing, C# source SHA-256 stale-DLL rebuild guard, and `UPSTREAM.json` patch management.
- `dotnet/HsHelmSimHost.csproj` & `sim_env.py`: Zero-patch `.NET 10` FasterStone simulator host exposing `HearthstoneSimEnv` (`reset`/`step`) for arbitrary Python strategies.
- `vendor/HearthPilot/`: Clean upstream `AmazingAmbudance/HearthPilot` Git Submodule (zero local edits).
