# hshelm-strategies

Official MIT-licensed non-neural strategy plugins for HearthStoneHelm:

- `hshelm_strategies.hsbox`: Real migrated Hearthstone Box 9222 CDP DOM reader (`box_api/*`), PaddleOCR / Apple Vision reader (`ocr/*`), and `HsBoxStrategy(StrategyProvider)`.
- `hshelm_strategies.rules`: Pure-Python heuristic rule-search strategies (`rule:tempo`, `rule:aggro`, `rule:control`, `rule:midrange`) with lethal detection, board-trade evaluation, mulligan, and choice scoring (zero GPU / zero .NET required; also used as millisecond MCP anti-rope fallback).
