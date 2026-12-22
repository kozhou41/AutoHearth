# hshelm-strategies

[简体中文](README.md) · **English**

Official non-neural strategy plugins for HearthStoneHelm, providing Windows Hearthstone Box drivers and fast heuristic anti-rope strategies.

## Included Modules

- `hshelm_strategies.hsbox`:
  - **Box DOM (`box_api/*`)**: Reads NetEase Hearthstone Box (`HSAng.exe`) recommendations and win-rate telemetry directly over CDP port `9222`, with on-demand UAC launch/restart and disconnect watchdog recovery.
  - **Box OCR (`ocr/*`)**: PaddleOCR / Apple Vision recognition for the Box recommendation panel with region calibration and visual verification.
  - **Protocol Adapter**: Exposes `HsBoxStrategy(StrategyProvider)`.
- `hshelm_strategies.rules`: Pure-Python heuristic strategies (`rule:tempo`, `rule:aggro`, `rule:control`, `rule:midrange`) featuring lethal detection, board-trade evaluation, mulligan, and choice scoring (zero GPU / zero .NET required; also serves as millisecond anti-rope fallback for external plugins).

## License

Including Box driver modules derived from the GPL-3.0 upstream baseline (`HSLegendArriver`), this package is licensed under the [GNU General Public License v3.0 (GPL-3.0)](LICENSE).
