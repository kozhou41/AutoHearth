<div align="center">
  <img src="frontend/public/logo.png" alt="HearthStoneHelm Logo" width="112" height="112" />
  <h1>HearthStoneHelm · 炉石星舵</h1>
  <p><strong>面向 macOS Apple Silicon 和 Windows x64 的《炉石传说》无端口决策与智能桌面客户端</strong></p>
  <p><strong>简体中文</strong> · <a href="README_EN.md">English</a></p>
  <p>
    <a href="https://github.com/xingbofeng/HearthStoneHelm/releases/latest"><img src="https://img.shields.io/github/v/release/xingbofeng/HearthStoneHelm?display_name=tag&label=Latest%20Release&color=16a34a" alt="Latest Release" /></a>
    <img src="https://img.shields.io/badge/Standard%20Ladder-Legend%20Proven%20%E5%B7%B2%E4%B8%8A%E4%BC%A0%E8%AF%B4-f59e0b" alt="Standard Ladder: Legend Proven" />
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0%20%2F%20MIT%20SDK-blue.svg" alt="License: AGPL-3.0 / MIT SDK" /></a>
    <img src="https://img.shields.io/badge/Platform-macOS%20arm64%20%26%20Windows%20x64-0f172a" alt="Platform: macOS arm64 & Windows x64" />
    <img src="https://img.shields.io/badge/Desktop-Electron%2034%20%2B%20Portless%20RPC-2563eb" alt="Electron 34 + Portless RPC" />
    <img src="https://img.shields.io/badge/Engine-HearthPilot%20%2B%20Box%20%2B%20Open%20SDK-ea580c" alt="HearthPilot + Box + Open SDK" />
  </p>
  <p>
    <a href="https://github.com/xingbofeng/HearthStoneHelm/releases/latest"><strong>⬇️ 下载稳定版（Stable · Latest）</strong></a>
    &nbsp;·&nbsp;
    <a href="https://github.com/xingbofeng/HearthStoneHelm/releases"><strong>🧪 体验预览版（Pre-release / Beta）</strong></a>
  </p>
</div>

---

> [!CAUTION]
> **免责声明 / Disclaimer（请务必阅读）**
>
> **本项目仅供个人技术学习、离线博弈 AI（神经搜索 / 强化学习）与桌面自动化工程交流研究使用，严禁用于任何商业用途、代练牟利或违反《炉石传说》及暴雪战网用户协议（EULA）的行为。**
>
> - 本项目完全基于公开日志解析与桌面交互技术构建，不修改、不注入、不破解游戏客户端内存或网络协议；
> - 在在线对局环境中使用任何第三方自动化工具均可能触发游戏官方风控机制并导致账号受限或封禁，**使用者须自行承担由此产生的一切风险与后果**，作者及贡献者不对任何直接或间接损失承担责任；
> - 如您不认同本声明，请立即停止下载、编译或使用本项目，并删除本地副本。

---

## 项目介绍

**HearthStoneHelm（炉石星舵）** 是一款支持 **macOS Apple Silicon（`arm64`）** 与 **Windows 10 / 11（`x64`）** 双平台的《炉石传说》智能桌面客户端，内置离线神经网络搜索与模拟训练引擎（`hshelm-sim-pilot` / HearthPilot）、跨平台对局感知与实战操作执行层（`hshelm-operator`）、炉石盒子 DOM/OCR 策略层（`hshelm-strategies`）以及开放策略协议（`hshelm-protocol`），**双端均已通过标准天梯传说分段连续实机实战验证**。

核心特性一览：

- **开箱即用 · 随包运行时 & 纯 IPC 通信**：安装包内置独立 Python 3.12（含标准库 `sqlite3`）、PyTorch、OpenCV、`.NET 10` 运行时、预编译 `FasterStone` / `HsHelmSimHost` 模拟器、默认官方模型与 Windows OCR 模型，首次启动无需额外安装运行环境。桌面端与内置引擎采用纯进程间通信（Electron stdio IPC），不监听任何本地端口；内建 `render-guard.cjs` 渲染崩溃/白屏自动诊断与软件渲染兜底，以及内置 SQLite 配置存储（双端自带、原子并发读写零丢失）。
- **Windows 按需申请管理员权限**：Windows 版默认以标准用户权限（`asInvoker`）静默启动，常规打开、参数配置、本地模型训练、配对评测、只读推荐及标准权限客户端挂机均免弹窗；仅在启动/重启炉石盒子或控制管理员权限游戏客户端时按需发起 UAC 提权。
- **内置本地模型训练中心与智能 CUDA 加速**：支持在桌面端训练专属卡组神经网络权重！自动识别硬件加速（Apple Silicon `Metal MPS` / Windows NVIDIA 按驱动与架构智能匹配 `cu132` / `cu128` / `cu124` 含 RTX 50 系列 Blackwell 兼容与实机矩阵预检 / `CPU`），按时间预算智能规划轮数、支持粘贴自定义 30 张套牌码（含卡画与悬停完整中文卡面预览）、断点暂停/恢复、同种子先后手配对评测与学习曲线分析、单卡组定向评测及 `.zip` 完整备份。
- **主页一键切换引擎与权重 · 智能联动实盘套牌**：作战中枢支持一键切换 **HearthPilot 引擎源码**（内置官方 / 上传 `.zip` 魔改版 / Git 分支拉取）与 **实战推理模型**（官方权重 / 本地训练 / 零源码便携 `.pt2` 推理包）；切到单卡组模型时自动联动对应套牌，进局后还会自动跟随 `Decks.log` 中的实盘 30 张构筑，不再因忘记切换套牌而错配。
- **开放 SDK 与第三方外部策略插件（MIT 协议）**：开发者无需了解 PyTorch 或 C# 模拟器，即可基于 [`packages/hshelm-strategy-template`](packages/hshelm-strategy-template) 编写独立 Python 策略或远程 HTTP 策略，通过「定时与系统 → 开放 SDK · 外部策略插件」以本地目录 / `.zip` / 远程 HTTP 挂载，在独立子进程中隔离运行并直接复用全部日志感知、超窄浮窗、拟人点击与崩溃守护能力。
- **双端自适应浮窗（全自动挂机 / 只读 AI 提示）与累计战绩**：支持全自动 **「开始挂机」** 与纯只读 **「开启 AI 提示」**，累计胜率与场数本地持久化；HearthPilot 模式下浮窗停靠左上角安全区（支持 macOS 全屏关后再开不丢失），Windows 盒子模式下自动停靠右上角避免遮挡盒子面板。
- **52 套标准卡组即选即用 & 完整实战机制热修**：内置 `37.2.2` 标准 52 套卡组（支持一键复制套牌代码与异画英雄皮肤归一化），完整支持四大古神四技能面板、13 张黑帝国 `2×2` 拼装面板、发现/抉择、**回溯时间线（完整同步 `RESET_GAME` 更新后的真实卡面、清理去重死锁并自动等待回溯展开动画）**、macOS `16:10` 刘海屏全屏黑边自适配坐标映射、指向型地标、风怒连击与 11–12 张手牌扇形坐标。
- **拟真人类交互（Humanization）与 7×24 自愈**：贝塞尔变速轨迹、开局「你好」问候表情、思考停顿、手牌扫视、端详敌方随从、棋盘彩蛋、低胜率认输、特征卡组秒投、传说目标名次停机/控分、常驻看门狗（`Resident`）及断线/热更弹窗自愈。

---

## 实机演示（标准天梯已上传说）

<div align="center">
  <img src="assets/demo_shaman.gif" alt="HearthStoneHelm 标准天梯传说分段实机全自动对局与浮窗演示" width="800" />
  <p><sub>macOS Apple Silicon 实机录制：已在标准天梯实战成功打上传说段位；演示为传说分段《克苏恩萨》自动出牌、古神四选一面板指向释放、双线攻击与左上角实时悬浮提示/日志窗</sub></p>
</div>

---

## 平台兼容性

| 操作系统与硬件架构 | 当前支持状态 | 详细说明 |
| :--- | :--- | :--- |
| **macOS · Apple Silicon（M1 / M2 / M3 / M4，`arm64`）** | **✅ 已完整支持（实机验证）** | **主要正式支持平台**（建议 macOS 14+，完整包内置 Python 3.12 / PyTorch MPS / `.NET 10` 运行时与默认模型）。原生提供 Quartz `CGWindowList` / `CGEvent` 拖拽输入、`16:9` 与 `16:10` 全屏黑边自适配坐标映射、Apple `Vision.framework` 视觉识别及战网断线/热更自愈。 |
| **macOS · Intel（`x86_64`）** | **⚠️ 未针对性适配与实测** | 缺少 Apple Silicon `MPS` 加速且未提供 `x64` 预构建安装包，建议使用 **M 系列芯片 Mac** 运行。 |
| **Windows 10 / 11（`x64`）** | **✅ 已完整支持（标准天梯实机验证）** | **正式支持平台**。安装版与便携版均内置独立 Python 3.12（含 SQLite）、CPU PyTorch、`.NET 10` 运行时、PaddleOCR 模型与 VC++ 运行库；默认标准权限启动免弹窗，启动炉石盒子或控制管理员权限游戏时按需 UAC 提权；作战中枢支持 **HearthPilot / 盒子 DOM（9222 直读）/ 盒子 OCR** 切换，NVIDIA 用户可在「模型训练」一键按需安装对应驱动的 CUDA 加速（支持 GTX 16/RTX 20–50 系列）。 |

---

## 使用说明

### 1. 下载与首次启动（开箱即用）

前往 [稳定版（Latest Release）](https://github.com/xingbofeng/HearthStoneHelm/releases/latest) 或 [全部版本 / 预览版（Releases）](https://github.com/xingbofeng/HearthStoneHelm/releases) 下载对应平台安装包：

- **macOS Apple Silicon**：下载 `HearthStoneHelm-*-arm64.dmg`（或 `*-arm64-mac.zip`），拖入 `/Applications` 双击运行。首次启动若缺少权限，按提示在「系统设置 → 隐私与安全性」为 HearthStoneHelm 开启 **辅助功能** 与 **屏幕录制** 即可自动进入作战中枢（若仅用于本地模型训练，可点击 **「仅使用模型训练」** 跳过游戏操作授权）。
- **Windows 10 / 11（`x64`）**：下载 `HearthStoneHelm-Setup-*-win-x64.exe`（安装版）或 `HearthStoneHelm-Portable-*-win-x64.exe`（便携版），双击即可以标准权限直接启动进入作战中枢（启动炉石盒子或控制管理员权限游戏客户端时将自动按需弹出 UAC 授权）：
  - **HearthPilot 本地模型**：直接读取 `Power.log` 本地推理，无需安装炉石盒子（默认 CPU，NVIDIA 显卡可在「模型训练 → 安装 CUDA 加速」按需启用 GPU 加速）。
  - **盒子 DOM（端口 `9222`） / 盒子 OCR**：使用盒子模式需另行安装网易炉石传说盒子；支持一键「启动盒子 / 校验区域 / 校准推荐区域 / 对齐 1920×1080」及盒子掉线自动重拉守护。

> 只有源码开发构建或自行编译自定义 C# 魔改引擎源码时才需要额外安装 `.NET 10 SDK`。随包运行时构建机制详见 [运行环境说明](CONTEXT.md)。

### 2. 日常挂机与 AI 提示

进入主界面 **「作战中枢」** 后仅需三步：
1. 在《炉石传说》进入「传统对战 → 选择套牌」，选中你的套牌（可直接在套牌下拉框下方点击 **「复制」** 复制 30 张卡组码导入游戏）；
2. 在 **HearthStoneHelm** 确认 **「当前引擎源码」**、**「当前推理模型」** 与 **「训练套牌选择」**（切换单卡组专训模型会自动联动对应套牌，进入对局后也会自动跟随 `Decks.log` 中的实盘构筑）；
3. 点击 **「开始挂机」** 全自动对战，或点击 **「开启 AI 提示」** 纯只读浮窗辅助。随时可按统一全局急停热键 **`Ctrl + Q`**（或点击右上角 **「急停」**）立即中止一切操作。

### 3. 本地模型训练与配对评测（模型训练中心）

从左侧导航进入 **「模型训练」**（或 macOS 授权页点击「仅使用模型训练」）：
- **训练任务**：支持 **在线自博弈（ExIt / Gumbel）** 与 **离线轨迹训练**，按时间预算自动规划轮数，支持粘贴自定义 30 张套牌码（自动校验、归一化异画皮肤、展示卡画与悬停中文卡面）、断点暂停/恢复、每轮自动显存清理与里程碑权重裁剪。
- **配对评测**：严格隔离随机发牌种子，支持 **52 套全池抽样** 与 **指定单卡组定向评测**，训练前/后模型同种子先后手镜像互换对战（40–500 局），输出胜率净变化（`pp`）、McNemar `p` 值、先/后手分项与学习曲线。
- **模型管理**：统一管理官方权重、本地训练产物、导入的 `.pt` / 零源码便携推理包（`.zip`）与完整训练备份，支持一键设为实战推理模型（自动联动对应套牌）或随时切回官方权重。

### 4. 自定义模型、便携推理包与魔改 HearthPilot 引擎

炉石星舵默认保留内置官方 `HearthPilot` 作为基座，支持社区微调权重、零源码便携推理包（`.pt2`）与魔改 HearthPilot 分支的隔离接入与一键切回。完整图文教程（含导入截图、单卡组评测避坑对比与作者一键导出命令）请阅读：

👉 **[《自定义模型与魔改 HearthPilot 引擎接入指南》](docs/CUSTOM_MODELS.md)**

- **官方架构微调权重**：在 **「模型训练 → 模型管理」** 直接导入 `.pt` 或训练备份 `.zip`。
- **只改了 Python 网络层（未改 C# 特征编码）**：作者运行一行 `uv run python scripts/export_portable_model.py ...` 导出零源码便携推理包 `.zip`（`portable_model.json` + `.pt2`），玩家免切引擎直接导入即可挂机与评测。
- **同时改了 C# 特征编码或模拟器（如 HSTF 主厨德 / 社区 Fork）**：在 **「定时与系统 → HearthPilot 引擎源码」** 点击 **「上传魔改引擎 (.zip)」** 或 **「Git 拉取魔改」**（支持直接贴含 `/tree/<分支>` 链接），自动隔离至 `data/custom_pilots/`、离线补齐 XML 并自动编译 `Experiment.dll`；导入后在 **主页「作战中枢」** 即可一键切换引擎或直接打开本地目录查看源码。

### 5. 第三方策略接入指南（开放 SDK · MIT 协议）

如果你希望**脱离 HearthPilot / PyTorch / .NET**，用自己的 Python 脚本、纯规则搜索、强化学习服务或大模型 HTTP API 驱动《炉石传说》，可以直接对接 **HearthStoneHelm 开放 SDK**，零成本复用我们的 `Power.log` 感知、超窄浮窗、拟人化操作与看门狗守护：

1. **拷贝模板仓**：从 [`packages/hshelm-strategy-template`](packages/hshelm-strategy-template)（MIT 协议）起步，编辑 `hshelm.toml` 与 `strategy.py` 中的 `StrategyProvider.decide(obs: GameObservation) -> DecisionTrace`：
   ```toml
   [strategy]
   id = "my.custom-bot"
   name = "我的自定义策略"
   version = "0.1.0"
   entrypoint = "strategy:MyStrategy"
   transport = "subprocess"
   modes = ["actuate", "advise"]
   timeout_ms = 4000
   ```
2. **本地离线对战验证**：使用随附脚本直接调用真实 FasterStone 模拟器跑配对评测：
   ```bash
   uv run python packages/hshelm-strategy-template/eval_sim.py --deck1 打脸法 --deck2 艾雅贼 --seeds 10
   ```
3. **接入桌面端运行**：
   - 在客户端打开 **「定时与系统 → 开放 SDK · 外部策略插件 → 管理外部策略」**；
   - 选择 **「本地目录 / .zip」** 挂载含 `hshelm.toml` 的文件夹或压缩包（以独立 UTF-8 JSON-Lines 子进程隔离运行，支持一键热重载），或在 **「远程 HTTP」** 中填入自定义推理服务地址；
   - 挂载并启用后，主页 **「作战中枢 → 决策模式」** 会自动出现 **`外部策略 (SDK)`** 选项，可像内置模型一样一键挂机或只读浮窗提示（外部插件超时或异常时自动触发内置防烧绳兜底，不会卡死对局）。

### 6. 桌面引擎通信与退出机制

- **纯 IPC 通信**：Electron 通过标准输入输出（stdio IPC）直连内置 Python 引擎 `desktop/engine/rpc_server.py`，不占用任何本地网络端口，也不受系统代理或防火墙干扰。
- **防白屏与渲染崩溃自愈**：`desktop/render-guard.cjs` 自动监听页面加载失败与 GPU 渲染进程崩溃，连续异常时自动展示可点击诊断页并支持一键切换软件渲染重启。
- **内置 SQLite 并发配置持久化**：所有界面设置、策略选择、窗口与风控参数统一由随包内置的 Python `sqlite3` 事务存储管理，彻底避免多处并发写入丢失配置，且在应用升级时自动保留。
- **智能关窗防误触**：**挂机运行中**点关闭按钮仅隐藏至 Dock / 托盘，防止误断排位；**待机空闲时**关闭窗口或按 `Cmd + Q` / `Alt + F4` 完整停机，后端监测父进程退出后自动清理子进程。

---

## 问题反馈与日志提交（重要）

> [!IMPORTANT]
> **遇到任何异常、报错、界面识别问题或对局卡顿，请优先前往 [GitHub Issues](https://github.com/xingbofeng/HearthStoneHelm/issues/new/choose) 使用内置模板提交反馈！**
>
> 为了能够快速复现并一次性定位问题，提交 Issue 时请务必附上以下三项信息：
> 1. **清晰的问题描述与复现步骤**：说明操作系统（macOS / Windows）、安装包版本、使用的模式（HearthPilot / 盒子 DOM / 盒子 OCR / 外部 SDK）、以及出错前的具体操作。
> 2. **完整现场截图**：包含炉石星舵界面截图、报错提示弹窗、以及当时《炉石传说》或炉石盒子窗口画面。
> 3. **诊断日志压缩包**：在应用内点击 **「定时与系统 → 导出诊断日志 (.zip)」**（或在 Windows 右下角托盘右键 **「打开日志目录」** 打包 `logs/` 下的最新日志），直接拖入 Issue 附件区上传。

---

## 项目架构

![HearthStoneHelm 系统架构](assets/architecture.zh-CN.png)

系统自上而下分为职责严格隔离的四层，各包具备清晰的开源协议与依赖边界：

1. **桌面交互壳层与随包运行时（`desktop/` + `frontend/`）**：Electron 34 宿主 + React 18 / Ant Design 5 控制台，通过无端口 stdio JSON-RPC 驱动模块化 `desktop/engine/`，并内置独立 Python 3.12、PyTorch、`.NET 10` 运行时、渲染防白屏守护与双端自适应鼠标穿透浮窗。
2. **多源决策与训练引擎层（`packages/hshelm-sim-pilot/` + `packages/hshelm-strategies/`）**：
   - `hshelm-sim-pilot`：封装纯净上游 `vendor/HearthPilot` 子模块、自定义魔改引擎隔离管理、零源码便携 `.pt2` 模型加载/导出、在线/离线训练与配对评测编排，以及跨语言 `.NET` 模拟宿主 `HsHelmSimHost`；
   - `hshelm-strategies`：承载 Windows 炉石盒子 `9222` CDP DOM 直读 / PaddleOCR 策略与毫秒级防烧绳兜底策略；
   - 通过 **MIT 协议层 `packages/hshelm-protocol/`**（`GameObservation` / `GameAction` / `DecisionTrace` / `StrategyProvider`）同时向第三方子进程 / 远程 HTTP 外部策略开放。
3. **感知、状态机与守护层（`packages/hshelm-operator/`）**：零 PyTorch / 零 .NET 耦合，专注 `Power.log` / `Decks.log` 增量感知、对局有限状态机（`FSM_action`）、日志后置确认流（`RecommendationFlow`）、古神 / 拼装 / 发现 / 回溯 `RESET_GAME` 热修、拟人化操作与 `Resident` 看门狗。
4. **跨平台系统适配层（`packages/hshelm-operator/src/hshelm_operator/core/adapters/platform/`）**：完整提供 Apple Silicon macOS 原生驱动（Quartz 窗口探测、`CGEvent` 拖拽、`16:9` 与 `16:10` 全屏黑边自适配映射、`mss` Retina 抓图、Apple `Vision.framework` 视觉识别、战网自动重连与热更自愈）以及 Windows Win32 窗口/输入与 UAC 适配。

---

## 目录结构

```text
HearthStoneHelm/
├── README.md / README_EN.md           # 中英文双语项目文档
├── CONTEXT.md                         # 随包运行时架构与跨平台打包说明
├── UPSTREAM.json                      # 双上游基线提交锁与 hslegend-arriver path_map 映射表
├── .gitmodules                        # HearthPilot Git Submodule 声明
├── Makefile                           # 本地 macOS（固定签名）/ CI 发布 / Windows / 上游同步统一入口
├── LICENSE                            # AGPL-3.0 整体开源协议
├── pyproject.toml / uv.lock           # uv Workspace（Python 3.12）统一依赖与工作区配置
├── assets/                            # 品牌图标、实机演示 GIF 与中英文最新系统架构图
├── docs/                              # 专题图文文档（CUSTOM_MODELS.md 自定义模型与魔改引擎指南）
├── patches/HearthPilot/               # 针对 HearthPilot submodule 的有序 *.patch 补丁队列（默认零侵入）
│
├── desktop/                           # ★ 桌面宿主与无端口模块化引擎
│   ├── main.cjs / preload.cjs         #   Electron 主进程、安全 IPC、目录选择器与原生目录打开
│   ├── rpc-bridge.cjs                 #   无端口 stdio NDJSON JSON-RPC 客户端桥（零本地端口）
│   ├── bundled-runtime.cjs            #   随包 Python / .NET 10 / 模拟器运行时路径探测与隔离
│   ├── render-guard.cjs               #   渲染进程崩溃与 GPU 白屏自动诊断 / 软件渲染兜底
│   ├── match-overlay.cjs              #   双端自适应鼠标穿透浮窗（macOS 全屏重显修复 / Windows 右上角停靠）
│   ├── afterPack.cjs                  #   双端打包钩子（macOS 固定证书深层签名 / Windows 随包运行时与清单校验）
│   ├── engine/                        #   无端口 Python 桌面后端（拆分为 9 个高内聚模块）
│   │   ├── rpc_server.py              #     stdio NDJSON 请求分发与优先级停机通道
│   │   ├── automation.py              #     挂机 / 只读 AI 提示会话编排与盒子守护
│   │   ├── training.py                #     模型训练、配对评测与模型导入导出接口
│   │   ├── settings.py                #     HearthPilot 引擎切换、风控/拟人化与全局配置接口
│   │   ├── plugins.py                 #     开放 SDK 外部策略挂载、热重载与卸载接口
│   │   ├── resident.py / schedule.py  #     7×24 常驻看门狗与定时启停调度
│   │   └── state.py / system.py       #     状态快照、实时日志流与系统环境探测
│   └── web-dist/ & splash.html        #   编译后的 React + Ant Design 5 静态资源包
│
├── frontend/                          # ★ 前端界面层（React 18 + TypeScript + Ant Design 5）
│   ├── src/components/                #   作战中枢（含引擎/模型双切换）、模型训练中心、对局浮窗、权限页、系统页
│   └── tests/                         #   浮窗、渲染守护、无端口 RPC 桥、随包运行时与卡牌图源单测
│
├── packages/                          # ★ 5 个解耦工作区核心包（uv workspace）
│   ├── hshelm-protocol/               #   [MIT] 开放策略协议数据契约（GameObservation / GameAction / StrategyProvider）
│   ├── hshelm-operator/               #   [GPL-3.0] 感知（Power.log/Decks.log）、状态机执行、守护、视口与 macOS/Win 平台驱动
│   ├── hshelm-strategies/             #   [GPL-3.0] Windows 炉石盒子 DOM/OCR 策略与内部防烧绳启发式兜底
│   ├── hshelm-sim-pilot/              #   [AGPL-3.0] HearthPilot 桥接、便携 .pt2 引擎、魔改引擎管理、训练/评测服务
│   │   ├── dotnet/                    #     HsHelmSimHost（.NET 10 跨语言模拟评测宿主）
│   │   └── vendor/HearthPilot/        #     ◆ [Git Submodule · 100% 纯净上游] AmazingAmbudance/HearthPilot
│   └── hshelm-strategy-template/      #   [MIT] 第三方开发者极简外部策略模板仓（hshelm.toml / strategy.py / eval_sim.py）
│
├── scripts/                           # ★ 构建、打包、模型导出与双上游同步工具集
│   ├── build_runtime.py               #   双端随包 Python / .NET / OCR / VC++ 运行时构建脚本
│   ├── cuda_runtime.py                #   Windows 按需智能 CUDA（cu132/cu128/cu124）隔离安装与真机 GPU 预检
│   ├── smoke_runtime.py               #   发行包离线自检（Python/PyTorch/模型/模拟器握手校验）
│   ├── export_portable_model.py       #   魔改 Python 网络一键导出零源码便携 .pt2 模型包
│   ├── export_sdk_repos.py            #   独立开源协议包导出工具
│   ├── env_bootstrap.py               #   源码开发环境准备脚本
│   ├── apply_patches.py / sync_upstream.py / update_pilot.py / replay_pilot.py
│
└── tests/                             # ★ 白盒与端到端回归测试套件
    ├── fixtures/                      #   真实标准天梯 Power.log 对局回放夹具
    ├── test_macos_port_and_pilot.py   #   macOS 16:10/16:9 坐标、古神/拼装/发现/回溯、模型联动与 Decks.log 自动跟牌单测
    ├── test_sdk_integration_and_packaging.py # 无端口 stdio RPC、外部插件生命周期、阻塞动作与回溯去重回归
    ├── test_portable_model.py         #   便携 .pt2 导出/加载、零步幅 expand 与非别名守卫回归
    ├── test_custom_pilot_manager.py   #   魔改引擎 zip/git 导入、离线 XML 补齐与隔离切换测试
    ├── test_training_center.py        #   本地训练、配对评测、断点恢复、显存清理与模型管理测试
    ├── test_bundled_runtime.py        #   随包运行时隔离、CUDA 降级与升级兼容测试
    └── test_windows_modes.py / test_upstream_tooling.py / test_battle_flow_bugfixes.py ...
```

---

## 开发、构建与上游同步

### 1. 源码开发快速启动

开发前提：[uv](https://docs.astral.sh/uv/)（托管 Python 3.12）、`.NET 10 SDK (>= 10.0.402)`、Node.js 22+、`pnpm 8+`（Windows 打包随包运行时需提供 Visual Studio 2026 的 x64 VC++ 可再发行文件）。

```bash
# 1. 克隆仓库并拉取 HearthPilot 子模块
git clone --recursive https://github.com/xingbofeng/HearthStoneHelm.git
cd HearthStoneHelm
make submodule-init

# 2. 准备 Python 依赖、编译 FasterStone 模拟器并下载官方默认模型
uv run --no-project --python 3.12 scripts/env_bootstrap.py --mirror official

# 3. 安装前端与桌面端依赖，构建界面并启动 Electron（无端口直连 desktop/engine/rpc_server.py）
pnpm --dir frontend install --frozen-lockfile
pnpm --dir desktop install --frozen-lockfile
pnpm --dir desktop run build:web
pnpm --dir desktop start
```

常用调试与验证命令：

```bash
# 系统权限与运行环境一键自检
uv run python -m hshelm_operator.guardian.selfcheck

# 离线 Power.log 真实推理回放验证
uv run python scripts/replay_pilot.py

# 运行全部 Python 回归测试 + 前端/桌面端单测 + 前端构建校验
make test

# 本地固定签名构建、安装并启动 macOS 客户端
make run-mac
```

### 2. 常用 `Makefile` 目标

| 分类 | 命令 | 说明 |
| :--- | :--- | :--- |
| **测试与校验** | `make test` | 运行全部 Python 回归测试（`test-py`）+ 前端/桌面端单测（`test-fe`）+ 前端构建（`web`） |
| **测试与校验** | `make signing-info` | 查看本机检测到的开发证书与 `/Applications/HearthStoneHelm.app` 的真实签名状态 |
| **本地 macOS** | `make build-mac-local` / `make install-mac` / `make run-mac` | 自动使用本机 `Apple Development` 固定证书深层签名打包（不掉 macOS 辅助功能/录屏权限）并安装启动 |
| **本地 macOS** | `make dmg-mac-local` / `make reset-mac-tcc` | 生成带随包运行时的本地 DMG/ZIP，或一键重置 macOS 权限以测试新用户引导 |
| **远端 CI macOS** | `make release-mac` / `make ci-mac` | 远端 CI 正式/预发布构建入口，默认禁止 ad-hoc（需传入 `RELEASE_CODE_SIGN_IDENTITY` 或显式 `ALLOW_ADHOC_RELEASE=1`） |
| **本地 Windows** | `make pack-win-local` / `make build-win-local` / `make run-win` | 本地打包 Windows 解压版 / Setup & Portable 安装包并校验 `asInvoker`（按需提权）清单 |
| **远端 CI Windows** | `make release-win` / `make ci-win` | 跑全套单测、打包 Windows Setup/Portable `.exe` 并生成 `SHA256SUMS.txt` |
| **双上游同步** | `make upstream-check` / `make sync-pilot` / `make sync-arriver-dry` / `make sync-arriver` | 检查并同步 `HearthPilot` 子模块与 Gitee `hslegend-arriver` 三方合并 |
| **清理** | `make clean` | 清理 `frontend/dist`、`desktop/web-dist`、`desktop/release` 与 `dist/` |

### 3. 双上游仓库更新与补丁维护

本项目通过根目录 [`UPSTREAM.json`](UPSTREAM.json) 精确锚定两大上游基线：
- **`packages/hshelm-sim-pilot/vendor/HearthPilot/`**（[`AmazingAmbudance/HearthPilot`](https://github.com/AmazingAmbudance/HearthPilot)）：纯净 Git Submodule + 编号补丁队列（[`patches/HearthPilot/`](patches/HearthPilot/README.md)）。
- **`hslegend-arriver`**（[`donaldyip/hslegend-arriver`](https://gitee.com/donaldyip/hslegend-arriver)）：不再保留旧的 `hslegend-arriver/` 根目录，而是由 `UPSTREAM.json` 中的 `path_map` 直接将上游相对路径映射到 `packages/hshelm-operator/`、`packages/hshelm-strategies/` 与 `packages/hshelm-sim-pilot/` 执行 `git merge-file` 三方合并。

```bash
# 1. 检查双上游新提交
make upstream-check

# 2. 更新 HearthPilot 子模块 + 重放补丁 + 重编 Experiment.dll
make sync-pilot
git add packages/hshelm-sim-pilot/vendor/HearthPilot UPSTREAM.json

# 3. 预演并执行 Gitee hslegend-arriver 三方合并（按 path_map 自动落位到 packages/）
make sync-arriver-dry
make sync-arriver
git add packages UPSTREAM.json

# 4. 仅切换官方权重（无需重编代码）
uv run python scripts/update_pilot.py status
uv run python scripts/update_pilot.py use /path/to/new-checkpoint.pt
```

> **预发布与正式发布流程（GitHub Actions）**：[.github/workflows/release.yml](.github/workflows/release.yml) 会自动识别带预发布后缀的标签（如 `v1.4.0-beta.1`、`v1.4.0-rc.1`）并将其发布为 **Pre-release**（不覆盖稳定版 `Latest`），同时绑定实际构建提交的 `target_commitish`；正式标签（如 `v1.4.0`）自动发布为 `Latest`。

---

## 参考项目及致谢

| 参考项目 | 仓库链接 | 参考版本 / Commit | 在本项目中的角色与参考内容 |
| :--- | :--- | :--- | :--- |
| **HearthPilot** | [AmazingAmbudance/HearthPilot](https://github.com/AmazingAmbudance/HearthPilot) | Commit `f417243` · Release `V6` · Patch `37.2.2`<br/>权重 `hearthpilot-r12a-eotv3-mild-18k.pt` | 核心策略与神经搜索推理层（`.NET 10` 搜索服务、`AutoStoneNet` 策略估值网络、52 套标准牌组及 `Power.log` 状态追踪器） |
| **HSLegendArriver（Arriver 原版）** | [donaldyip/hslegend-arriver（Gitee）](https://gitee.com/donaldyip/hslegend-arriver) | Tag `v2026.12.14` · Commit `f55b499` | 操作层上游基线，提供对局状态机、盒子 DOM/OCR 驱动、日志后置校验与常驻守护流程 |
| **HSArriver-Moyu** | [tomoe1-1/HSArriver-Moyu](https://github.com/tomoe1-1/HSArriver-Moyu) | Tag `v2026.11.10` · Commit `4a8ced1` | 日志后置条件确认、古神/拼装/发现/回溯修复、鼠标轨迹、认输规则与常驻守护参考 |
| **AutoHS** | [learnerLj/AutoHS](https://github.com/learnerLj/AutoHS)<br/>[Yiyuan-Dong/AutoHS](https://github.com/Yiyuan-Dong/AutoHS) | Commit `3becbf3` | 早期状态机脉络与 macOS 平台底层适配参考（Quartz、Unity 拖拽兼容与 Apple Vision OCR） |
| **FasterStone / SoloStone** | [KeyStarr/SoloStone](https://github.com/KeyStarr/SoloStone) | Commit `8f58654` | 高速写时复制（CoW）离线《炉石传说》规则仿真引擎基线 |
| **SabberStone & HearthDb** | [HearthSim/SabberStone](https://github.com/HearthSim/SabberStone)<br/>[HearthSim/HearthDb](https://github.com/HearthSim/HearthDb) | Commit `1db6e27` | C# 炉石模拟核心实体/任务模型与卡牌数据库基础 |

衷心感谢 **AmazingAmbudance**、**Donald-Yip**、**tomoe1-1**、**Yiyuan-Dong**、**learnerLj**、**KeyStarr** 及 **HearthSim 社区** 全体贡献者的开源分享。

> **商标与免责声明**：*Hearthstone*（《炉石传说》）与 *Blizzard*（暴雪）相关名称、图标及商标均归 Blizzard Entertainment, Inc. 或其各自权利人所有；本项目独立于 Blizzard Entertainment，未获其背书或授权。

---

## 开源协议

本项目采用清晰的分层开源协议，既严格遵守上游 Copyleft 兼容性，也为第三方策略开发者提供友好边界：

- **开放策略协议与模板（`packages/hshelm-protocol/`、`packages/hshelm-strategy-template/`）**：遵循 **MIT License**，允许第三方开发者以任意开源或闭源协议编写、分发并挂载外部策略插件；
- **操作执行层与盒子策略层（`packages/hshelm-operator/`、`packages/hshelm-strategies/`）**：遵循 **GNU General Public License v3.0 (`GPL-3.0`)**；
- **模拟与神经推理层（`packages/hshelm-sim-pilot/` / `HearthPilot` / `FasterStone`）**：遵循 **GNU Affero General Public License v3.0 (`AGPL-3.0`)**；
- 依据 `GPL-3.0` 与 `AGPL-3.0` 第 13 条组合兼容条款，本项目整体发行版以 **[GNU Affero General Public License v3.0 (AGPL-3.0)](LICENSE)** 协议开源发布，完整保留各上游项目的原始版权声明与许可证文件。
