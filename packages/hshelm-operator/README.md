# hshelm-operator

**简体中文** · [English](README_EN.md)

跨平台（macOS Apple Silicon & Windows x64）《炉石传说》实机感知与操作执行层 SDK（零 PyTorch 依赖、零 .NET 依赖、零硬编码策略）。

## 核心模块

- `perception/`：`Power.log` / `Decks.log` 增量状态机（`LogState`）、卡牌库解析（`card_catalog`）、战网昵称与日志目录自动识别、内置 SQLite 并发配置存储（`config_store.py`），以及规范化 `GameObservation` 适配器。
- `viewport/`：macOS Quartz 与 Windows Win32 窗口跟踪、`16:9` / `16:10` 坐标映射、小窗口自适应模板匹配、ROI 区域校准与屏幕截取。
- `actuator/`：拟人化贝塞尔鼠标驱动（`click_driver` 与 10 模块 `humanization` 拟真交互）、对局有限状态机（`fsm_action`）、大厅与选牌入口识别（`battle_entry`）及统一操作层（`OperationLayer`）。
- `guardian/`：特征卡组与低胜率认输规则、炉石存活与断线/热更自动恢复、内存监控、诊断导出与环境自检。
- `runtime/`：`HearthstoneLiveEnv`、无死锁外部策略子进程运行器（`SubprocessStrategyRunner`）、远程 HTTP 策略客户端（`RemoteHttpStrategyRunner`）、插件注册管理（`PluginRegistryManager`）与协议桥接（`ProtocolEngineBridge`）。
- `telemetry/`：结构化对局日志、实时动作流、日志分级与持久化累计战绩。
- `assets/`：随包内置的 `cards.json`、`card_rules.json` 与 UI 模板图片。
- `cli.py`：`hshelm` 命令行工具（`play`、`inspect-plugin`、`replay-log`、`doctor`）。

## 开源协议

本模块派生自 GPL-3.0 上游基线（`HSLegendArriver`），遵循 [GNU General Public License v3.0 (GPL-3.0)](LICENSE)。
