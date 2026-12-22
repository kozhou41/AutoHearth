# hshelm-strategies

**简体中文** · [English](README_EN.md)

HearthStoneHelm 官方非神经网络策略插件包，包含 Windows 炉石盒子驱动与轻量级纯规则防烧绳策略。

## 内置策略模块

- `hshelm_strategies.hsbox`：
  - **盒子 DOM 模式 (`box_api/*`)**：通过 Chromium DevTools Protocol（端口 `9222`）直读网易炉石传说盒子（`HSAng.exe`）推荐动作与胜率，支持按需 UAC 提权拉起、重启与断线自愈守护。
  - **盒子 OCR 模式 (`ocr/*`)**：基于 PaddleOCR / Apple Vision 实时识别盒子推荐面板，支持自定义区域框选与校验。
  - **协议封装**：提供标准 `HsBoxStrategy(StrategyProvider)` 适配器。
- `hshelm_strategies.rules`：纯 Python 启发式规则策略（`rule:tempo`、`rule:aggro`、`rule:control`、`rule:midrange`），内置斩杀检测、随从交换估值、换牌与抉择评分（零 GPU / 零 .NET 依赖，同时作为外部插件超时时的毫秒级防烧绳兜底策略）。

## 开源协议

本模块包含源自 GPL-3.0 上游基线（`HSLegendArriver`）的盒子驱动代码，遵循 [GNU General Public License v3.0 (GPL-3.0)](LICENSE)。
