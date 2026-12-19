<div align="center">
  <img src="frontend/public/logo.png" alt="HearthStoneHelm Logo" width="112" height="112" />
  <h1>HearthStoneHelm</h1>
  <p><strong>Hearthstone Desktop Client for Apple Silicon macOS and Windows x64</strong></p>
  <p><a href="README.md">简体中文</a> · <strong>English</strong></p>
  <p>
    <a href="https://github.com/xingbofeng/HearthStoneHelm/releases/latest"><img src="https://img.shields.io/github/v/release/xingbofeng/HearthStoneHelm?display_name=tag&label=Latest%20Release&color=16a34a" alt="Latest Release" /></a>
    <img src="https://img.shields.io/badge/Standard%20Ladder-Legend%20Proven-f59e0b" alt="Standard Ladder: Legend Proven" />
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0-blue.svg" alt="License: AGPL-3.0" /></a>
    <img src="https://img.shields.io/badge/Platform-macOS%20arm64%20%26%20Windows%20x64-0f172a" alt="Platform: macOS arm64 & Windows x64" />
    <img src="https://img.shields.io/badge/Desktop-Electron%2034%20%2B%20Ant%20Design%205-2563eb" alt="Electron + Ant Design 5" />
    <img src="https://img.shields.io/badge/Engine-HearthPilot%20%2B%20Box%20DOM%2FOCR-ea580c" alt="HearthPilot + Box DOM/OCR" />
  </p>
  <p>
    <a href="https://github.com/xingbofeng/HearthStoneHelm/releases/latest"><strong>⬇️ Download Latest Release (GitHub Releases)</strong></a>
  </p>
</div>

---

> [!CAUTION]
> **Disclaimer (Important — Please Read First)**
>
> **This project is strictly for personal educational study, offline game-AI (neural search / reinforcement learning) research, and desktop engineering exchange. Commercial use, boosting/monetization, or any usage violating Blizzard Entertainment's End User License Agreement (EULA) or *Hearthstone* Terms of Service is strictly prohibited.**
>
> - This software relies solely on public log parsing and standard OS desktop automation; it does not read, inject, or modify game memory or network packets.
> - Using any third-party automation tool in live online matches may violate game policies and result in account restrictions or permanent suspension. **You assume full and sole responsibility for all risks and consequences.** The authors and contributors bear no liability for any direct or indirect damages.
> - If you do not agree with these terms, please stop downloading, building, or using this project immediately and delete all local copies.

---

## Overview

**HearthStoneHelm** is a cross-platform desktop application for **macOS Apple Silicon (`arm64`)** and **Windows 10 / 11 (`x64`)** that combines an **offline neural search & rule simulation engine (`HearthPilot`)** with a **battle-hardened finite-state execution engine (`HSLegendArriver`, natively ported and refactored)** while keeping the **strategy and operation layers strictly decoupled**. Both platforms are **live-verified in Standard Legend ranked matches**; Windows additionally supports seamless switching between **HearthPilot**, **Hearthstone Box DOM (port `9222`)**, and **Hearthstone Box OCR**.

In HearthPilot mode, **HearthStoneHelm** parses Hearthstone's official `Power.log` and `Decks.log` directly, runs lookahead simulations in `.NET 10 FasterStone` paired with a `PyTorch` Policy-Value Transformer (natively accelerated via Apple Silicon `Metal MPS` on macOS, or CPU/CUDA on Windows), and drives OS-native input primitives through a clean `DecisionEnginePort` contract. In Windows Box modes, it preserves full upstream Box capabilities—one-click launch, live ROI validation & calibration, 1920×1080 alignment, and automatic disconnect/hang watchdog recovery:

- **Built-in Local Model Training Center (Self-Play / Offline Training · Paired Evaluation · Model Manager)**: Train custom neural weights for your own *Hearthstone* decks directly inside the desktop app—no CLI required! Auto-detects hardware acceleration (Apple Silicon `Metal MPS` / `CUDA` / `CPU`), plans rounds & games from a time budget, supports pasting custom Hearthstone deckstrings (with 30-card visual art preview & hero-skin normalization), online ExIt self-play & offline rollout training, checkpoint pause/resume (preserving weights, AdamW optimizer state & opponent pool), mirrored same-seed paired evaluation with learning curves, and one-click promotion to live inference or `.zip` run backup/restore.
- **Cross-Platform Floating HUD (Autonomous Pilot & Read-Only AI Hint)**: Run full hands-free autonomous play via **Start Pilot**, or toggle **AI Hint** for a non-intrusive read-only overlay. Docks cleanly outside the top-left board edge in HearthPilot mode, and automatically docks top-right in Windows Box modes so it never overlaps Box's left-side panel.
- **Modern Desktop Experience & First-Run Auto Environment Wizard**: Built with **Electron + React 18 + Ant Design 5**, featuring persistent light / dark / system theme switching (`Ctrl + Shift + L`), automatic `:8765` backend lifecycle management, and a dedicated step-by-step Initialization Page for dependencies & OS permissions supporting **Tsinghua TUNA**, **USTC**, and **Official** mirrors.
- **52 Built-in Standard Ladder Deck Models**: Ships with 52 trained Standard deck profiles for Patch `37.2.2` (including one-click deckstring copy), automatic alternate hero-skin deckstring normalization, live multi-step turn route visualization, and real-time win-probability telemetry.
- **Full Mechanics & Hotfix Coverage**: Complete support for all four Old Gods (`C'Thun`, `N'Zoth`, `Y'Shaarj`, and `Yogg-Saron` 40s animation window), 13 Black Empire `2×2` Assemble panels, Discover / Choose-One, **Rewind timelines (neural win-rate evaluation for Keep vs. Rewind plus full `GAME_RESET` state recovery)**, targeted Locations, hand-targeted interactions, Warlock Rifts, dual-side opponent board placement, Windfury / Mega-Windfury, and 11–12 card hand geometry.
- **Humanized Motion & Risk Controls**: Bezier variable-speed mouse trajectories, **start-of-game `"Greetings"` emote**, start-of-turn thinking pauses, hand glancing, opponent minion inspection, board interactive easter eggs, consecutive low-winrate auto-concede, deck-signature surrender rules, and Legend target rank auto-stop / rank-holding.
- **24/7 Unattended Self-Healing**: Built-in `Resident` watchdog, idle disconnect modal auto-reconnect, live patch modal auto-exit & Battle.net auto-relaunch, balance-notice modal dismissal, and automatic unlimited `Power.log` provisioning (`FileSizeLimit.Int=-1`).

---

## Live Demo (Standard Legend Proven)

<div align="center">
  <img src="assets/demo_shaman.gif" alt="HearthStoneHelm Standard Legend Autonomous Gameplay & Floating HUD Demo" width="800" />
  <p><sub>Recorded live on Apple Silicon macOS after climbing to Standard Legend autonomously: Standard Legend <em>C'Thun Shaman</em> minion plays, Old God 4-choice targeted abilities, combat, and top-left real-time floating strategy HUD</sub></p>
</div>

---

## Platform Compatibility & Roadmap

| OS & Architecture | Current Status | Details |
| :--- | :--- | :--- |
| **macOS · Apple Silicon (`M1 / M2 / M3 / M4`, `arm64`)** | **✅ Fully Supported & Live-Verified** | **Primary officially supported platform** (macOS 13 Ventura or later recommended). Includes native `arm64` Electron app (`.app` / `.dmg`), PyTorch `Metal MPS` GPU acceleration, Quartz `CGWindowList` / `CGEvent` native input & `16:9` letterbox coordinate mapping, Apple `Vision.framework` detection, and Battle.net auto-reconnect/update recovery. |
| **macOS · Intel (`x86_64`)** | **⚠️ Untested / Community** | Lacks Apple Silicon `MPS` hardware neural acceleration (CPU-only fallback) and prebuilt `x64` installers. An **Apple Silicon (M-Series) Mac** is strongly recommended. |
| **Windows 10 / 11 (`x64`)** | **✅ Fully Supported & Live-Verified** | **Officially supported platform**. Both Setup and Portable `.exe` builds embed a native **`requireAdministrator`** UAC manifest so Win32 mouse input, global `Ctrl + Q` emergency stop, and one-click Hearthstone Box launching work out of the box. Supports **HearthPilot**, **Box DOM (`9222`)**, and **Box OCR** modes, one-click Box launcher / ROI validation / calibration / `1920×1080` alignment, automatic Box disconnect/hang watchdog recovery, top-right click-through HUD, and full humanization (start-of-game Greetings emote, board clicks, hand sweeps, minion hovers). |

### Windows Quick Start

1. **Download Installer**: Grab `HearthStoneHelm-Setup-*-win-x64.exe` (NSIS installer) or `HearthStoneHelm-Portable-*-win-x64.exe` (portable) from [GitHub Latest Release](https://github.com/xingbofeng/HearthStoneHelm/releases/latest) and approve the native UAC prompt on launch.
2. **Environment Wizard**: Choose **Box Runtime Only** (lightweight, no `.NET 10` / `PyTorch` required) or **Full HearthPilot Environment** (supports Tsinghua TUNA, USTC, and Official mirrors).
3. **Select Decision Mode**:
   - **Box DOM (Recommended · port `9222`)**: Click **Launch Box** to start `HSAng.exe --remote-debugging-port=9222` and read recommendations directly over CDP (sub-second, zero recommendation OCR); includes **Align 1920×1080** and **Validate Regions**.
   - **Box OCR**: Reads the left-side `打法参考A` panel via PaddleOCR, complete with **Validate Regions** (live dark-red header check + 16-region annotated preview) and **Calibrate Regions** (DPI-aware interactive drag overlay).
   - **HearthPilot Local Model**: Runs directly from `Power.log` without Hearthstone Box (supports autonomous play & read-only AI Hint; defaults to CPU, optional CUDA in Schedule & System).
4. **Box Disconnect Watchdog**: When Resident Watchdog is enabled, if Hearthstone Box crashes, hangs, or drops port `9222`, Helm automatically terminates the hung process, restarts Box in the active mode, and resumes automation seamlessly.

To build locally on Windows (Python 3.12 + pnpm 8):

```powershell
py -3.12 scripts/env_bootstrap.py --box-only --mirror official  # drop --box-only to include HearthPilot
pnpm --dir frontend install --frozen-lockfile
pnpm --dir desktop install --frozen-lockfile
pnpm --dir desktop run build:web
pnpm --dir desktop start
```

Use `make build-win-local` (or `pnpm --dir desktop run dist:win:local`) when building locally without Windows symlink privileges, or `make release-win` (`pnpm --dir desktop run dist:win`) in CI; both verify the embedded `requireAdministrator` manifest automatically.

---

## Getting Started

### 1. First-Run Environment Setup (Auto-Download & One-Click Installer)

HearthPilot mode requires both the **Operation Layer Python environment** and the **`HearthPilot` Strategy/Simulation environment**. You do **not** need to install these manually—on first launch, if any component is missing, the React UI automatically opens the **Environment Setup Wizard** (with an 8-second auto-start countdown, and also accessible anytime via the topbar **Env Wizard** button or **Schedule & System** tab):

| Component | Layer | Automated Provisioning |
| :--- | :--- | :--- |
| **`uv` + Operation Layer Python `3.12`** | Operation (`pyproject.toml`) | Installs `uv`, creates `.venv`, and syncs `OpenCV`, `Pillow`, and `PyObjC / Quartz` (macOS native window & input drivers) |
| **`HearthPilot` Python Inference Env** | Strategy (`HearthPilot/requirements.txt`) | Installs and verifies `PyTorch >= 2.3` (Apple Silicon `MPS` acceleration enabled automatically) and `NumPy` |
| **`.NET 10 SDK (>= 10.0.402)`** | Strategy (`HearthPilot/fasterstone/global.json`) | Verifies `.NET 10.0.402+` (`arm64`) SDK and automatically installs it into `~/.dotnet` when missing or outdated |
| **`FasterStone` C# Simulator** | Strategy (`HearthPilot/exp/Experiment.csproj`) | Restores NuGet packages, builds `Experiment.dll` (`Release`), and runs `advisor-live-smoke` verification |
| **Neural Policy-Value Checkpoint (`.pt`)** | Strategy (`HearthPilot/checkpoints/`) | Automatically downloads `hearthpilot-r12a-eotv3-mild-18k.pt` (~52 MB) if missing and verifies its official `SHA-256` checksum |
| **Hearthstone Client Logging** | Game Config (`log.config` / `client.config`) | Provisions `[Power]`, `[Decks]`, and `[LoadingScreen]` logging and removes the `10MB` log truncation cap |

#### Built-in Package Mirror Sources (Selectable in UI & CLI)

- **Tsinghua University Open Source Mirror (`tuna`)**: `https://pypi.tuna.tsinghua.edu.cn/simple` + accelerated NuGet / release channels (with automatic fallback to official upstream)
- **USTC Open Source Software Mirror (`ustc`)**: `https://pypi.mirrors.ustc.edu.cn/simple` + accelerated NuGet / release channels
- **Official Upstream (`official`)**: `https://pypi.org/simple` + `api.nuget.org` + Microsoft `.NET` CDN + GitHub Releases

You can also run the full 6-stage environment bootstrapper from the terminal in one command:

```bash
# Official upstream sources
python3 scripts/env_bootstrap.py --mirror official

# Tsinghua University TUNA mirror (recommended in Mainland China)
python3 scripts/env_bootstrap.py --mirror tuna

# USTC Open Source mirror
python3 scripts/env_bootstrap.py --mirror ustc
```

> **macOS Permissions**: Before starting automation on macOS, grant **Accessibility** (for Quartz mouse input) and **Screen & System Audio Recording** (for window geometry & modal detection) to `HearthStoneHelm` under **System Settings → Privacy & Security** (or click the built-in permission shortcut button in the System tab).

---

### 2. Daily Usage

#### Option A: Download Prebuilt Desktop Installer (Recommended · macOS & Windows)

- **Download from [GitHub Latest Release](https://github.com/xingbofeng/HearthStoneHelm/releases/latest)**:
  - **macOS Apple Silicon**: Grab `HearthStoneHelm-*-arm64.dmg` (or `*-arm64-mac.zip`), drag **`HearthStoneHelm.app`** into `/Applications`, and launch it;
  - **Windows 10 / 11 (`x64`)**: Grab `HearthStoneHelm-Setup-*-win-x64.exe` or `HearthStoneHelm-Portable-*-win-x64.exe` and launch it (approves native UAC Administrator elevation automatically).
- **Run Desktop Client from Source** (clone with `--recursive` to fetch the `HearthPilot` submodule):
  ```bash
  git clone --recursive https://github.com/xingbofeng/HearthStoneHelm.git
  # Or run `make submodule-init` inside an existing clone
  pnpm --dir desktop start
  ```

Once inside the **Cockpit**:
1. Open *Hearthstone*, enter **Traditional Hearthstone → Choose Deck**, and highlight your deck (you can copy the exact deckstring directly below the deck selector via **Copy Deck Code**);
2. In **HearthStoneHelm**, filter by class and select the matching trained strategy profile;
3. Click **Start Pilot** (to take back mouse control immediately at any moment, press the unified global emergency-stop hotkey **`Ctrl + Q`** across macOS & Windows, or click **Emergency Stop** in the top-right corner; `Ctrl + Q` is used instead of `Cmd + Q` on macOS so it never accidentally force-quits foreground *Hearthstone*).

#### Option B: CLI Diagnostics & Packaging

```bash
# 20-point environment & OS permission self-check
uv run python hslegend-arriver/selfcheck.py

# Offline Power.log neural inference replay test
uv run python scripts/replay_pilot.py

# Run white-box & platform regression unit tests
uv run pytest -q

# Build frontend & package Apple Silicon macOS installer (.app / .dmg / .zip)
pnpm --dir desktop run dist:mac
```

---

### 3. Local Model Training & Paired Evaluation (Model Training Center)

HearthStoneHelm includes a full built-in **Model Training** workbench (and the first-run onboarding wizard also offers a dedicated **Model Training** entry that skips game-window permissions and mouse/keyboard setup):

- **Training Jobs List & New Training Workspace**:
  - Sticky top sub-navigation integrates **Training**, **Evaluation**, and **Models** alongside live hardware acceleration telemetry (Apple Silicon `MPS` / `CUDA` / `CPU`).
  - Supports both **Online Self-Play (ExIt / Gumbel search)** and **Offline Rollout Training** (reusing existing `.jsonl` trajectories), with automatic round/game scheduling from your time budget or full manual tuning.
  - Pick from 52 built-in Standard decks or **paste any custom Hearthstone deckstring** (live validation, hero-skin normalization, and visual 30-card preview); configure opponents across all 52 built-in decks, targeted built-in matchups, or pasted custom opponent lists.
  - Full training jobs list with status, key parameters, loss metrics, and evaluation delta badges; features **bounded streaming logs**, **breakpoint pause & resume** (preserving AdamW optimizer momentum and opponent pool), **per-round accelerator cache cleanup & milestone checkpoint pruning** (cutting 100-round disk usage by ~85%+), and one-click **Reuse Parameters**.
- **Evaluation Jobs List & Learning Curves**:
  - Manage all historical paired evaluations in a dedicated jobs list, launch new evaluations, or open any saved full report.
  - Uses strictly held-out seeds with **mirrored first/second-player seat swaps** (from 40-game quick benchmarks up to 500-game deep verification), reporting win-rate delta (`pp`), McNemar `p`-value, seat splits, paired win/loss flips, per-opponent breakdowns, and multi-round learning curves.
- **Model Management & One-Click Live Deployment**:
  - Browse official, locally trained, and imported checkpoints; rename, reveal on disk, export `.pt` weights, export/restore complete `.zip` run archives, promote any checkpoint to live inference with one click, or revert to the official checkpoint anytime.

---

### 4. Automatic `:8765` Backend Lifecycle Management

The Electron client manages the local `:8765` Python server and its `.NET 10` / `PyTorch` child inference process tree end-to-end:

1. **Auto-Spawn & Orphan Adoption**: On launch, Electron probes `hslegend-arriver/log/ui_port.txt` and `127.0.0.1:8765..8768` (with explicit loopback proxy-bypass rules so system proxies never cause blank screens). If no backend is active, it spawns `hslegend-arriver/web_ui.py --no-browser` in an isolated process group; if a previous local instance exists, it adopts ownership via `token`.
2. **Accidental-Close Protection**: Clicking the window close button `✕` **while a match is actively running** hides the window to the Dock so your ranked game is uninterrupted; clicking `✕` **while idle** or pressing **`Cmd + Q`** performs a full shutdown.
3. **3-Tier Zero-Orphan Shutdown**:
   - **Tier 1 (Graceful Stop)**: Sends `POST /api/cancel` + `POST /api/serve/stop` so `web_ui.py` halts the FSM, calls `HearthPilotPlanner.close()` to terminate `autostone_advisor_bridge.py` and `dotnet Experiment.dll` (explicitly sparing *Hearthstone* and *Battle.net*), removes `log/ui_port.txt`, and exits;
   - **Tier 2 (Process-Group Termination)**: Escalates to process-group `SIGTERM -> SIGKILL` if shutdown exceeds `2.0s`;
   - **Tier 3 (Parent-PID Watchdog)**: `web_ui.py` monitors `HEARTHSTONEHELM_PARENT_PID` and self-terminates all child inference processes within `3s` even if Electron is force-killed (`SIGKILL`).

---

### 5. Dual-Upstream Update & Patch Maintenance Guide

HearthStoneHelm pins both upstream baselines in [`UPSTREAM.json`](UPSTREAM.json) and provides standardized one-command update workflows:

- **`HearthPilot/`** ([`AmazingAmbudance/HearthPilot`](https://github.com/AmazingAmbudance/HearthPilot)): Managed as a **pure Git Submodule + numbered patch queue ([`patches/HearthPilot/`](patches/HearthPilot/README.md))** with zero invasive edits inside the submodule.
- **`hslegend-arriver/`** ([`donaldyip/hslegend-arriver`](https://gitee.com/donaldyip/hslegend-arriver)): Tracked inside the main repository (preserving 1:1 relative paths) and synced via **pinned-baseline `git merge-file` 3-way merges**, keeping GitHub Actions CI Gitee-free while preserving clean diffs and PR ergonomics.

#### (1) Check Both Upstreams for New Commits

```bash
make upstream-check
# Equivalent to: python3 scripts/sync_upstream.py check
```

This compares both GitHub `HearthPilot` and Gitee `hslegend-arriver` against `UPSTREAM.json` and classifies incoming upstream changes into `files_fast_forward`, `files_three_way_merge`, and `files_ignored`.

#### (2) Upgrade Only the `HearthPilot` Neural Checkpoint (`.pt`, No Rebuild Required)

```bash
# Inspect active checkpoint, inference device (MPS / CUDA / CPU), and .NET worker status
uv run python scripts/update_pilot.py status

# Import, activate, and hot-verify a new upstream .pt checkpoint via offline Power.log replay
uv run python scripts/update_pilot.py use /path/to/new-checkpoint.pt
```

#### (3) Update Upstream `HearthPilot` Source (Submodule + Patch Replay + Simulator Rebuild)

```bash
# 1. Fetch latest HearthPilot commit, idempotently replay patches/HearthPilot/*.patch,
#    update UPSTREAM.json, and rebuild Experiment.dll when .NET 10 SDK is installed
make sync-pilot
# Or pin to a specific tag/commit:
# python3 scripts/sync_upstream.py sync-pilot --target <tag-or-sha>

# 2. Run the full regression & offline replay test suite
make test

# 3. Commit the updated submodule pointer and UPSTREAM.json
git add HearthPilot UPSTREAM.json
git commit -m "chore(upstream): sync HearthPilot to <short-sha>"
```

> **How to add a local patch to `HearthPilot` (prefer handling it in `hslegend-arriver/src/hslegend/adapters/hearthpilot/` first; use a patch only when upstream source must change)**:
> 1. Edit files inside `HearthPilot/` and verify locally;
> 2. Run `make export-pilot-patch NAME=fix-xxx` to export `patches/HearthPilot/0001-fix-xxx.patch`;
> 3. Run `python3 scripts/apply_patches.py reset && make apply-patches` to verify idempotent replay (`reset` only reverts tracked files and preserves `checkpoints/*.pt` and build outputs);
> 4. Commit the `.patch` file; CI and contributors automatically replay it via `make submodule-init` / `make apply-patches`.

#### (4) Sync Upstream Gitee `donaldyip/hslegend-arriver` (3-Way Merge)

```bash
# 1. Dry-run first (read-only preview of fast-forward & 3-way merge files)
make sync-arriver-dry

# 2. Run the 3-way merge (automatically skips ignore_paths such as overlay_qt.py / web/ / tests/ / *.bat)
make sync-arriver
# Or target a specific tag/commit:
# python3 scripts/sync_upstream.py sync-arriver --target <tag-or-sha>

# 3. Inspect results:
#    - Zero conflicts: UPSTREAM.json's hslegend-arriver.commit is bumped automatically.
#    - Conflicts: standard <<<<<<< / ======= / >>>>>>> markers are written to the conflicting files;
#      resolve them, update hslegend-arriver.commit in UPSTREAM.json, and verify.

# 4. Run full tests & local build before committing
make test
git add hslegend-arriver UPSTREAM.json
git commit -m "chore(upstream): sync hslegend-arriver to <tag-or-sha>"
```

To audit all local modifications and additions in `hslegend-arriver/` relative to the pinned upstream baseline at any time:

```bash
make arriver-diff
```

#### (5) Updating a Local Clone After Pulling Changes

```bash
git pull
make submodule-init   # Sync HearthPilot submodule and idempotently replay patches/HearthPilot/*.patch
uv sync --frozen --group pilot
```

---

## Architecture

![HearthStoneHelm Architecture](assets/architecture.en.png)

The system is organized into four strictly decoupled layers from top to bottom:

1. **Desktop Client Shell (`desktop/` + `frontend/`)**: Electron host and React + Ant Design 5 dual-theme UI handling deck selection & deckstring copying, live strategy-chain visualization, risk/humanization settings, multi-mirror environment setup, and `:8765` process tree lifecycle management.
2. **Strategy & Inference Layer (`HearthPilot/` + `HearthPilotPlanner`)**: Incrementally parses `Power.log` and `Decks.log`, enumerates legal moves and runs Gumbel / Beam EV lookahead in the `.NET 10 FasterStone` simulator, and evaluates states (including Rewind timeline outcomes) with the `PyTorch` policy-value network.
3. **Decoupled API Contract & Operation FSM Layer (`DecisionEnginePort` → `OperationLayer` / `FSM_action`)**: Bridges strategy and execution strictly through pure value objects (`ProposedAction` / `SlotRef`); the operation layer imports zero PyTorch or .NET modules and owns match FSM transitions, log postcondition verification, special-card hotfixes, humanized Bezier motion, and the `Resident` watchdog.
4. **OS Platform Adapter (`hslegend-arriver/src/hslegend/adapters/platform/`)**: Provides complete native drivers for Apple Silicon macOS (`Quartz CGWindowList`, native `CGEvent` drag events, centered `16:9` letterbox mapping, Retina `mss` capture, Apple `Vision.framework` OCR, automated reconnect, and Battle.net patch recovery), alongside Win32 window and input drivers for Windows.

---

## Directory Structure & Upstream Alignment

Both upstream codebases use their exact official repository names (case-sensitive: `HearthPilot/` and `hslegend-arriver/`), with pinned upstream commits tracked in [`UPSTREAM.json`](UPSTREAM.json):

```text
HearthStoneHelm/
├── README.md / README_EN.md       # Bilingual (Chinese & English) documentation
├── UPSTREAM.json                  # Exact pinned commits & ignore rules for both upstreams
├── .gitmodules                    # HearthPilot Git Submodule definition
├── Makefile                       # Unified build, release, test & upstream sync targets
├── LICENSE                        # AGPL-3.0 license
├── pyproject.toml / uv.lock       # Unified Python 3.12 package & dependency manifest
├── assets/                        # Brand icon & light-mode bilingual architecture diagrams
├── patches/HearthPilot/           # ★ [Patch Queue] Ordered *.patch files for HearthPilot submodule (currently empty)
│
├── desktop/                       # ★ [Custom · Desktop Host] Electron shell (Apple Silicon macOS & Windows packaging)
│   ├── main.cjs / preload.cjs     #   :8765 process-tree lifecycle, 3-tier zero-orphan shutdown, theme persistence & native menus
│   ├── match-overlay.cjs          #   Adaptive translucent click-through HUD (top-left in HearthPilot / top-right in Windows Box modes)
│   ├── afterPack.cjs              #   Cross-platform packaging hook (macOS code signing / Windows requireAdministrator & icon patch)
│   └── web-dist/ & splash.html    #   Bundled React + Ant Design 5 app (launches 3-step onboarding wizard when perms/deps missing)
│
├── frontend/                      # ★ [Custom · WebUI Frontend] React 18 + TypeScript + Ant Design 5
│   └── src/components/            #   Light/dark cockpit, Model Training Center, Match HUD, 3-step onboarding, risk/human panels
│
├── scripts/                       # ★ [Custom · Bootstrap, Patching & Upstream Sync Tooling]
│   ├── env_bootstrap.py           #   6-stage Operation + HearthPilot installer (Tsinghua TUNA / USTC / Official mirrors)
│   ├── apply_patches.py           #   Idempotent patch apply / export / reset tool for HearthPilot submodule
│   ├── sync_upstream.py           #   Dual-upstream checker, submodule sync & 3-way merge tool for hslegend-arriver
│   ├── update_pilot.py            #   Upstream HearthPilot checkpoint hot-switcher & status probe
│   └── replay_pilot.py            #   Offline Power.log -> HearthPilot -> OperationLayer end-to-end replay verifier
│
├── HearthPilot/                   # ◆ [Git Submodule · 100% Pure Upstream] AmazingAmbudance/HearthPilot
│   ├── client/                    #   [Upstream] Incremental Power.log / Decks.log state parser & Hearthstone log config
│   ├── exp/                       #   [Upstream] AutoStoneNet PyTorch inference bridge, training scripts & 52 Standard decks
│   ├── fasterstone/               #   [Upstream] .NET 10 offline Hearthstone rule simulator & search worker (SabberStoneCore + HsSim)
│   ├── checkpoints/               #   [Local Weights · gitignored] Neural checkpoints (.pt) & SHA256SUMS.txt
│   └── requirements.txt           #   [Upstream] HearthPilot Python dependency manifest
│
├── hslegend-arriver/              # ◆ [Upstream 1:1 Operation Chassis + Platform Extensions] donaldyip/hslegend-arriver (Gitee)
│   ├── FSM_action.py              #   [Upstream Chassis + Platform Hooks] Main battle FSM loop (1:1 relative path for 3-way merge)
│   ├── web_ui.py / hsctl.py       #   [Upstream Chassis + API Extensions] Local :8765 HTTP API server, Resident watchdog & CLI
│   ├── click.py / manual_controller.py / battle_entry.py / log_op.py / log_state.py ...
│   ├── calibrate_roi.py / region_overlay.py / screen_regions.py # Windows Box ROI validation, dark-red header detector & 15-target overlay calibrator
│   ├── src/box_api/ & src/capture/#   Windows Hearthstone Box launcher, health monitor, port 9222 CDP DOM reader & desktop capture
│   ├── constants/ & fsm_runtime/  #   [Upstream Chassis] Board geometry constants, concede detector & turn runtime helpers
│   ├── cards.json & rules/        #   [Upstream Chassis] Hearthstone card metadata & deck-signature surrender rules
│   └── src/hslegend/              #   Hexagonal decoupled architecture package
│       ├── domain/ & application/ #   [Upstream Chassis] Domain action contracts (ProposedAction) & postcondition flow (RecommendationFlow)
│       └── adapters/
│           ├── legacy/ & arriving/#   [Upstream Chassis] Old Gods / Assemble / Discover / Rewind / Location action mappers & hotfixes
│           ├── hearthpilot/       #   ★ [Custom · Strategy & Training Bridge] HearthPilotPlanner, local training & paired evaluation services
│           └── platform/          #   ★ [Custom · OS Platform Adapter] Apple Silicon macOS drivers (Quartz / 16:9 / Vision OCR / Battle.net heal) + Windows Win32 adapters
│
└── tests/                         # ★ [Custom · White-Box Regression Suite]
    ├── fixtures/                  #   Real Standard ladder Power.log replay fixtures
    ├── test_macos_port_and_pilot.py # macOS geometry, mechanics (Old Gods/Assemble/Discover/Rewind) & live inference replay unit tests
    ├── test_training_center.py    #   Local model training, paired evaluation, accelerator cleanup, pause/resume & model management tests
    ├── test_upstream_tooling.py   #   Submodule patch-queue & Gitee 3-way merge unit tests
    └── test_windows_modes.py      #   Windows 3-mode switching, Box launcher/restart, panel detection & watchdog regression tests
```

> **Upstream Sync & Patching Workflow**:
> - **Updating Strategy & Simulation (`HearthPilot`)**: `HearthPilot/` is a clean Git Submodule—run `make sync-pilot` to fetch upstream, replay any `patches/HearthPilot/*.patch` files, and rebuild `Experiment.dll`. To add a local patch in the future, edit inside `HearthPilot/` and run `make export-pilot-patch NAME=your-change`.
> - **Merging Operation Layer Upstream (`donaldyip/hslegend-arriver`)**: Run `make upstream-check` to inspect new Gitee commits, `make sync-arriver-dry` to preview the merge plan, and `make sync-arriver` to fast-forward untouched files and 3-way merge (`git merge-file`) locally modified files cleanly without affecting `hslegend-arriver/src/hslegend/adapters/hearthpilot/` or `platform/`.

---

## Development & Build

The root [`Makefile`](Makefile) cleanly separates **local development & persistent macOS signing**, **remote CI/CD macOS releases**, and **Windows packaging**.

### 1. Developer Prerequisites

- **Python / Backend**: [uv](https://docs.astral.sh/uv/) (manages Python 3.12 & `.venv`), `.NET 10 SDK (>= 10.0.402)`
- **Frontend / Desktop**: Node.js 20+ and `pnpm` (first-time setup: `pnpm --dir frontend install && pnpm --dir desktop install`)

### 2. `Makefile` Target Reference

| Category | Target | Description |
| :--- | :--- | :--- |
| **Test & Check** | `make test` | Runs Python unit tests (`test-py`), overlay tests (`test-fe`), and frontend build check (`web`) |
| **Test & Check** | `make test-py` / `make test-fe` | Runs Python pytest suite or `frontend/tests/matchOverlay.test.mjs` individually |
| **Test & Check** | `make web` | Builds `frontend/` and syncs assets into `desktop/web-dist/` |
| **Test & Check** | `make signing-info` | Prints detected local `Apple Development` cert, release signing config, and installed `.app` signature/DR |
| **Local macOS** | `make build-mac-local` | Fast local arm64 `.app` build signed with your persistent `Apple Development` identity (skips DMG compression) |
| **Local macOS** | `make install-mac` | Local signed build + `ditto` install to `/Applications/HearthStoneHelm.app` + `codesign --verify --deep --strict` |
| **Local macOS** | `make run-mac` | Runs `install-mac` and launches `/Applications/HearthStoneHelm.app` |
| **Local macOS** | `make dmg-mac-local` | Builds locally signed `.dmg` + `.zip` + `dist/mac/SHA256SUMS.txt` |
| **Local macOS** | `make reset-mac-tcc` | Resets macOS TCC permissions (`Accessibility`, `ScreenCapture`, `AppleEvents`) for `com.hearthstonehelm.desktop` to test fresh onboarding |
| **Remote CI macOS** | `make release-mac` | Builds signed release macOS DMG/ZIP + checksums into `dist/mac/` using `RELEASE_CODE_SIGN_IDENTITY` (and optional `RELEASE_KEYCHAIN_PATH`) |
| **Remote CI macOS** | `make ci-mac` | CI pipeline entrypoint: runs all tests followed by `release-mac` |
| **Local Windows** | `make pack-win-local` | Fast local unsigned unpacked Windows build (`desktop/release/win-unpacked/`) + UAC manifest check |
| **Local Windows** | `make build-win-local` | Local unsigned Windows NSIS installer + Portable `.exe` build (no symlink privileges needed) + UAC manifest check |
| **Local Windows** | `make run-win` | Runs `pack-win-local` and launches `HearthStoneHelm.exe` elevated via Explorer |
| **Local Windows** | `make verify-win-manifest` | Verifies embedded `requireAdministrator` manifest in built Windows `.exe` binaries |
| **Remote CI Windows** | `make release-win` / `make ci-win` | Runs full test suite, builds Windows Setup & Portable `.exe`, verifies UAC manifest, and writes `dist/win/SHA256SUMS.txt` |
| **Upstream & Patches** | `make upstream-check` | Checks both `HearthPilot` (GitHub) and `hslegend-arriver` (Gitee) for new upstream commits |
| **Upstream & Patches** | `make sync-pilot` / `make apply-patches` | Updates the `HearthPilot` submodule and idempotently replays `patches/HearthPilot/*.patch` |
| **Upstream & Patches** | `make sync-arriver-dry` / `make sync-arriver` | Dry-runs or executes a 3-way merge from Gitee `hslegend-arriver` and updates `UPSTREAM.json` |
| **Cleanup** | `make clean` | Removes `frontend/dist`, `desktop/web-dist`, `desktop/release`, and `dist/` |

### 3. Persistent macOS Code Signing & CI Isolation

macOS TCC binds **Accessibility** and **Screen Recording** grants to an app's code signature identity:

- **Why ad-hoc (`-`) breaks on local rebuilds**: Every ad-hoc rebuild generates a new volatile `CDHash`, silently invalidating existing Privacy & Security switches even when they still appear toggled on.
- **Automatic persistent local signing**: [`desktop/afterPack.cjs`](desktop/afterPack.cjs) and [`Makefile`](Makefile) auto-detect your login keychain's `Apple Development` certificate and sign deeply, producing a stable Designated Requirement bound to `com.hearthstonehelm.desktop` + your certificate CN. **Grant permissions once, and every subsequent `make install-mac` / `make run-mac` keeps TCC valid** (automatically falls back to `-` on machines without an Apple certificate).
- **Isolated CI / Release signing**: `make release-mac` and `make ci-mac` forbid ad-hoc signing by default and require `RELEASE_CODE_SIGN_IDENTITY` (enabling `--options runtime --timestamp` automatically for `Developer ID Application:` certificates):

```bash
# Remote CI signed release (via CI Secrets or .env.local)
RELEASE_CODE_SIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)" \
RELEASE_KEYCHAIN_PATH="$RUNNER_TEMP/build.keychain-db" \
make ci-mac

# Explicit unsigned CI preview build
ALLOW_ADHOC_RELEASE=1 make ci-mac
```

### 4. Hot-Reload Local Dev Loop

For rapid UI or backend iteration without repackaging `.app`:

```bash
# Terminal 1: Start local :8765 backend
uv run python hslegend-arriver/web_ui.py --no-browser

# Terminal 2: Start Vite HMR dev server (or `pnpm --dir desktop start` for live Electron dev)
pnpm --dir frontend run dev
```

---

## Reference Projects & Versions

| Project | Repository | Reference Version / Tag / Commit ID | Role & Contribution |
| :--- | :--- | :--- | :--- |
| **HearthPilot** | [AmazingAmbudance/HearthPilot](https://github.com/AmazingAmbudance/HearthPilot) | Commit `f417243` · Release `V6` · Patch `37.2.2` Build `260747`<br/>Checkpoint `hearthpilot-r12a-eotv3-mild-18k.pt` | Strategy & neural-search inference engine (`.NET 10` search worker, `AutoStoneNet` policy-value network, 52 Standard deck profiles, and `Power.log` state parser) |
| **HSLegendArriver (original Arriver)** | [donaldyip/hslegend-arriver (Gitee)](https://gitee.com/donaldyip/hslegend-arriver) | Tag `v2026.12.14` · `main` Commit `f55b499` (`develop` `4d73db4`) | Direct upstream baseline for `hslegend-arriver/`, providing the battle state machine, Box DOM/OCR execution, postcondition checks, and Resident watchdog |
| **HSArriver-Moyu** | [tomoe1-1/HSArriver-Moyu](https://github.com/tomoe1-1/HSArriver-Moyu) | Tag `v2026.11.10` · Commit `4a8ced1` | Derived from HSLegendArriver and referenced for log postcondition checks, Old Gods / Assemble / Discover / Rewind fixes, mouse trajectories, surrender rules, and the `Resident` watchdog |
| **AutoHS** | [learnerLj/AutoHS](https://github.com/learnerLj/AutoHS)<br/>[Yiyuan-Dong/AutoHS](https://github.com/Yiyuan-Dong/AutoHS) | Commit `3becbf3` (`learnerLj/AutoHS`) | Early FSM lineage and macOS adaptation reference (Quartz window discovery, `16:9` centered coordinate mapping, Unity `LeftMouseDragged` drag compatibility, and Apple Vision OCR) |
| **FasterStone / SoloStone** | [KeyStarr/SoloStone](https://github.com/KeyStarr/SoloStone) | Commit `8f58654` (Patch `37.0.0`) | High-speed Copy-on-Write offline *Hearthstone* rules simulation baseline |
| **SabberStone & HearthDb** | [HearthSim/SabberStone](https://github.com/HearthSim/SabberStone)<br/>[HearthSim/HearthDb](https://github.com/HearthSim/HearthDb) | Commit `1db6e27` | Core C# *Hearthstone* entity/task simulation model and card database foundation |

---

## Acknowledgements

Sincere thanks to the open-source authors and communities whose work made this project possible:

- **AmazingAmbudance** for open-sourcing [HearthPilot](https://github.com/AmazingAmbudance/HearthPilot), bringing the high-speed Patch `37.2.2` `FasterStone` simulator and Expert Iteration (`ExIt`) neural search models to the community;
- **Donald-Yip** for creating [HSLegendArriver (original Arriver)](https://gitee.com/donaldyip/hslegend-arriver), and **tomoe1-1** for maintaining the derivative project [HSArriver-Moyu](https://github.com/tomoe1-1/HSArriver-Moyu);
- **Yiyuan-Dong** and **learnerLj** for their foundational work on the **AutoHS** project series and early macOS native adaptation;
- **KeyStarr (`SoloStone`)** and all contributors of the **HearthSim community (`SabberStone`, `HearthDb`)** for the underlying C# simulator foundation.

> **Disclaimer**: This project is intended strictly for offline game-tree simulation research, AI decision-architecture study, and cross-platform desktop engineering education. Please respect game rules and platform terms of service. *Hearthstone* and *Blizzard* names, icons, and trademarks are the property of Blizzard Entertainment, Inc. or their respective owners; this project is independent of and not endorsed by Blizzard Entertainment.

---

## License

This project maintains strict Copyleft license compatibility with its upstream components:

- The strategy & simulation engine (`HearthPilot` / `FasterStone` / `SabberStone`) is licensed under the **GNU Affero General Public License v3.0 (`AGPL-3.0`)**;
- The battle FSM & operation chassis (`HSArriver-Moyu` / `HSLegendArriver`) is licensed under the **GNU General Public License v3.0 (`GPL-3.0`)**;
- In accordance with Section 13 of `GPL-3.0` and `AGPL-3.0`, this combined work is distributed under the **[GNU Affero General Public License v3.0 (AGPL-3.0)](LICENSE)**, preserving all original upstream copyright and license notices.
