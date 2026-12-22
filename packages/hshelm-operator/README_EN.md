# hshelm-operator

[简体中文](README.md) · **English**

Cross-platform (macOS Apple Silicon & Windows x64) live *Hearthstone* perception and execution SDK (zero PyTorch, zero .NET, zero hardcoded strategy logic).

## Core Modules

- `perception/`: Real `Power.log` / `Decks.log` incremental parser (`LogState`), `card_catalog`, BattleTag & log path auto-detection, built-in SQLite concurrent config persistence (`config_store.py`), and canonical `GameObservation` adapter.
- `viewport/`: Native macOS Quartz & Windows Win32 window tracking, `16:9` / `16:10` coordinate geometry, small-window adaptive template matching, ROI calibration, and screen capture.
- `actuator/`: Human-like Bezier mouse input (`click_driver` + 10-module `humanization`), match FSM (`fsm_action`), lobby/deck-select detection (`battle_entry`), and unified `OperationLayer`.
- `guardian/`: Surrender rules, *Hearthstone* liveness & reconnect/patch recovery, memory watch, diagnostic export, and self-check.
- `runtime/`: `HearthstoneLiveEnv`, deadlock-free `SubprocessStrategyRunner`, `RemoteHttpStrategyRunner`, `PluginRegistryManager`, and `ProtocolEngineBridge`.
- `telemetry/`: Structured battle logs, live action feed, log classifier, and persistent cumulative stats.
- `assets/`: Packaged `cards.json`, `card_rules.json`, and UI template images.
- `cli.py`: `hshelm` CLI (`play`, `inspect-plugin`, `replay-log`, `doctor`).

## License

Derived from the GPL-3.0 upstream baseline (`HSLegendArriver`), this package is licensed under the [GNU General Public License v3.0 (GPL-3.0)](LICENSE).
