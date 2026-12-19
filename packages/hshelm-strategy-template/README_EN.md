# hshelm-strategy-template

[简体中文](README.md) · **English**

Minimal MIT-licensed Open SDK starter template for building third-party *Hearthstone* strategies for HearthStoneHelm (no PyTorch or .NET coupling required).

## Quickstart Workflow

1. **Implement your strategy**: Edit `StrategyProvider.decide(obs) -> DecisionTrace` in `strategy.py` and configure metadata & entrypoint in `hshelm.toml`.
2. **Offline benchmark against FasterStone**:
   ```bash
   uv run python eval_sim.py --deck1 打脸法 --deck2 艾雅贼 --seeds 10
   ```
3. **Run live or mount into the desktop client**:
   - CLI read-only/live mode: `uv run hshelm play --strategy . --mode advise`
   - Desktop hot-mount: Open **Schedule & System → Open SDK · External Strategy Plugins → Manage External Strategies** in HearthStoneHelm and select this directory (or upload as a `.zip`).
