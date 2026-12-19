# hshelm-operator

MIT-licensed real Hearthstone live operation SDK (zero PyTorch, zero .NET, zero strategy hardcoding):

- `perception/`: Real `Power.log` / `LogState` / `card_catalog` / BattleTag & log path auto-detection + canonical `GameObservation` adapter.
- `viewport/`: Real macOS Quartz & Windows Win32 window tracking, 16:9 coordinate geometry, ROI calibration, and screen capture.
- `actuator/`: Real human-like Bezier mouse (`click_driver` + 10-module `humanization`), match FSM (`fsm_action`), manual controller, lobby entry, and `OperationLayer`.
- `guardian/`: Real surrender rules, Hearthstone liveness & auto-restart, memory watch, diagnostics, and self-check.
- `runtime/`: `HearthstoneLiveEnv`, deadlock-free `SubprocessStrategyRunner` (dedicated stderr drain thread + strict `req_id` matching), `RemoteHttpStrategyRunner`, `PluginRegistryManager`, `ProtocolEngineBridge`, and Chromium-safe `pick_safe_port`.
- `telemetry/`: Structured battle logs, live action feed, log classifier, and persistent cumulative stats.
- `assets/`: Packaged `cards.json`, `card_rules.json`, and UI template images.
- `cli.py`: `hshelm` CLI (`play`, `inspect-plugin`, `replay-log`, `safe-port`, `doctor`).
