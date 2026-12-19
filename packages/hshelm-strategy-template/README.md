# hshelm-strategy-template

**简体中文** · [English](README_EN.md)

面向第三方开发者的极简 HearthStoneHelm 开放策略模板仓（MIT 协议，零 PyTorch / 零 .NET 强耦合）。

## 快速闭环

1. **编写策略**：编辑 `strategy.py` 中的 `StrategyProvider.decide(obs) -> DecisionTrace`，在 `hshelm.toml` 中填写策略 ID、名称、卡组与入口。
2. **真实 FasterStone 离线配对评测**：
   ```bash
   uv run python eval_sim.py --deck1 打脸法 --deck2 艾雅贼 --seeds 10
   ```
3. **真机直跑或挂载桌面端**：
   - 命令行只读/自动：`uv run hshelm play --strategy . --mode advise`
   - 桌面端热挂载：在 HearthStoneHelm **「定时与系统 → 开放 SDK · 外部策略插件 → 管理外部策略」** 选择本目录或打包为 `.zip` 上传即可。
