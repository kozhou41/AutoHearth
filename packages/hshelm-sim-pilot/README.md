# hshelm-sim-pilot

**简体中文** · [English](README_EN.md)

基于 **AGPL-3.0** 协议的 HearthPilot 与 FasterStone 离线模拟、神经网络搜索推理与本地模型训练引擎包。

## 核心模块

- `planner.py` / `advisor.py` / `deck_utils.py`：封装 `.NET 10` `Experiment.dll` 模拟器与 PyTorch `AutoStoneNet` 神经网络实时推理、只读 AI 提示、异画英雄皮肤归一化与 30 张卡组码工具。
- `training_service.py` / `training_worker.py`：内置 ExIt 在线自博弈与离线轨迹训练编排、断点暂停/恢复、双学习曲线采样、同种子先后手镜像配对评测（支持全池抽样与单卡组定向评测）及模型仓库管理。
- `custom_pilot_manager.py` / `portable_model.py`：支持社区魔改 HearthPilot 引擎（`.zip` / Git 分支）的隔离导入、自动构建与一键切换，以及零源码便携 `.pt2` 模型包导出与加载。
- `strategy.py` / `trainer.py`：标准 `StrategyProvider` 与 `TrainerProvider` 协议适配器。
- `hardware.py` / `dll_guard.py` / `upstream_sync.py`：CUDA / Metal MPS / CPU 硬件探测与实机预检、C# 源码 SHA-256 过期 DLL 自动重编守护及上游补丁管理。
- `dotnet/HsHelmSimHost.csproj` & `sim_env.py`：零侵入 `.NET 10` FasterStone 模拟宿主，向任意 Python 策略开放 `HearthstoneSimEnv`（`reset` / `step`）离线评测环境。
- `vendor/HearthPilot/`：纯净上游 [`AmazingAmbudance/HearthPilot`](https://github.com/AmazingAmbudance/HearthPilot) Git Submodule。
