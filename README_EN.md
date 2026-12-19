<div align="center">
  <img src="frontend/public/logo.png" alt="HearthStoneHelm Logo" width="112" height="112" />
  <h1>HearthStoneHelm</h1>
  <p><strong>Portless Hearthstone Neural-Search & Open-SDK Desktop Client for Apple Silicon macOS and Windows x64</strong></p>
  <p><a href="README.md">简体中文</a> · <strong>English</strong></p>
  <p>
    <a href="https://github.com/xingbofeng/HearthStoneHelm/releases/latest"><img src="https://img.shields.io/github/v/release/xingbofeng/HearthStoneHelm?display_name=tag&label=Latest%20Release&color=16a34a" alt="Latest Release" /></a>
    <img src="https://img.shields.io/badge/Standard%20Ladder-Legend%20Proven-f59e0b" alt="Standard Ladder: Legend Proven" />
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0%20%2F%20MIT%20SDK-blue.svg" alt="License: AGPL-3.0 / MIT SDK" /></a>
    <img src="https://img.shields.io/badge/Platform-macOS%20arm64%20%26%20Windows%20x64-0f172a" alt="Platform: macOS arm64 & Windows x64" />
    <img src="https://img.shields.io/badge/Desktop-Electron%2034%20%2B%20Portless%20RPC-2563eb" alt="Electron 34 + Portless RPC" />
    <img src="https://img.shields.io/badge/Engine-HearthPilot%20%2B%20Box%20%2B%20Open%20SDK-ea580c" alt="HearthPilot + Box + Open SDK" />
  </p>
  <p>
    <a href="https://github.com/xingbofeng/HearthStoneHelm/releases/latest"><strong>⬇️ Download Stable (Latest Release)</strong></a>
    &nbsp;·&nbsp;
    <a href="https://github.com/xingbofeng/HearthStoneHelm/releases"><strong>🧪 Try Preview (Pre-release / Beta)</strong></a>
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

**HearthStoneHelm** is a cross-platform desktop client for **macOS Apple Silicon (`arm64`)** and **Windows 10 / 11 (`x64`)** featuring an offline neural-search & training engine (`hshelm-sim-pilot` / HearthPilot), a cross-platform perception & execution chassis (`hshelm-operator`), Windows Hearthstone Box DOM/OCR strategies (`hshelm-strategies`), and an MIT-licensed Open Strategy SDK (`hshelm-protocol`). Both platforms are **live-verified in Standard Legend ranked matches**.

Key highlights:

- **Zero-Setup Bundled Runtime & Pure IPC**: Ships with standalone Python 3.12 (including stdlib `sqlite3`), PyTorch, OpenCV, the `.NET 10` runtime, prebuilt `FasterStone` / `HsHelmSimHost` workers, a verified default checkpoint, and Windows PaddleOCR models—zero extra environment setup on first launch. Electron talks directly to the modular `desktop/engine/` backend over pure stdio IPC (zero local listening ports), backed by `render-guard.cjs` crash recovery and built-in SQLite transactional config persistence (zero lost settings under concurrent writes).
- **Windows On-Demand UAC Elevation**: Launches as a standard user (`asInvoker`) with zero startup UAC prompts—training, evaluation, configuration, read-only AI hints, and standard-privilege gameplay work immediately; elevation is requested on demand only when launching/restarting Hearthstone Box or controlling an elevated game client.
- **Built-in Local Model Training Center & Smart CUDA**: Train custom neural weights right inside the app with automatic hardware acceleration (Apple Silicon `Metal MPS`, smart Windows NVIDIA `cu132` / `cu128` / `cu124` auto-selection with RTX 50 Blackwell support and real GPU matmul pre-flight verification, or `CPU`), time-budget round scheduling, custom 30-card deckstrings with card art & full-card hover preview, pause/resume checkpoints, mirrored same-seed paired evaluations with learning curves, and `.zip` backups.
- **Home-Screen Engine & Model Switching with Smart Deck Sync**: Switch **HearthPilot engine sources** (built-in official, uploaded `.zip` forks, or Git branch clones) and **inference checkpoints** (official weights, local runs, or zero-code portable `.pt2` bundles) right from the Cockpit—with one-click folder reveal, automatic deck sync when picking a single-deck model, and live `Decks.log` auto-follow of your real queued 30-card deck.
- **Open SDK & External Strategy Plugins (MIT)**: Third-party developers can build custom Python or remote HTTP bots without touching PyTorch or `.NET` using [`packages/hshelm-strategy-template`](packages/hshelm-strategy-template), mount them via **Schedule & System → Open SDK · External Strategy Plugins** (local directory, `.zip`, or HTTP), run them in isolated subprocesses, and reuse the full perception, floating HUD, humanized clicker, and watchdog stack.
- **Cross-Platform Floating HUD & Persistent Cumulative Stats**: Supports hands-free **Start Pilot** and read-only **AI Hint** with persistent cumulative win rate and match count; docks top-left in HearthPilot mode (with macOS fullscreen recreate-on-hide stability) and top-right in Windows Box modes so it never covers Box's panel.
- **52 Built-in Standard Decks & Battle Mechanics Coverage**: Full `37.2.2` Standard deck catalog with hero-skin normalization, all four Old Gods 4-choice panels, 13 Black Empire `2×2` Assemble panels, Discover/Choose-One, **full Rewind (`RESET_GAME`) recovery (authoritative post-reset card resolution, consumed-state reset & animation settle wait)**, macOS `16:10` notch-fullscreen letterbox black-bar coordinate mapping, targeted Locations, Windfury, and 11–12 card hand geometry.
- **Humanized Interaction & 24/7 Self-Healing**: Bezier mouse trajectories, start-of-game `"Greetings"` emote, thinking pauses, hand sweeps, minion hovers, board clicks, low-winrate auto-concede, deck-signature surrender rules, Legend rank stop/hold, and `Resident` disconnect/patch auto-recovery.

---

## Live Demo (Standard Legend Proven)

<div align="center">
  <img src="assets/demo_shaman.gif" alt="HearthStoneHelm Standard Legend Autonomous Gameplay & Floating HUD Demo" width="800" />
  <p><sub>Recorded live on Apple Silicon macOS after climbing to Standard Legend autonomously: Standard Legend <em>C'Thun Shaman</em> minion plays, Old God 4-choice targeted abilities, combat, and top-left real-time floating strategy HUD</sub></p>
</div>

---

## Platform Compatibility

| OS & Architecture | Current Status | Details |
| :--- | :--- | :--- |
| **macOS · Apple Silicon (`M1 / M2 / M3 / M4`, `arm64`)** | **✅ Fully Supported & Live-Verified** | **Primary officially supported platform** (macOS 14+ recommended; bundles Python 3.12, PyTorch `Metal MPS`, `.NET 10` runtime & default checkpoint). Includes native Quartz `CGWindowList` / `CGEvent` drag input, `16:9` & `16:10` fullscreen letterbox black-bar mapping, Apple `Vision.framework` detection, and Battle.net reconnect/patch recovery. |
| **macOS · Intel (`x86_64`)** | **⚠️ Untested / Community** | Lacks Apple Silicon `MPS` hardware acceleration and prebuilt `x64` installers. An **Apple Silicon (M-Series) Mac** is strongly recommended. |
| **Windows 10 / 11 (`x64`)** | **✅ Fully Supported & Live-Verified** | **Officially supported platform**. Setup & Portable `.exe` packages bundle standalone Python 3.12 (with built-in SQLite), CPU PyTorch, `.NET 10` runtime, PaddleOCR models, and VC++ runtimes; starts as standard user (`asInvoker`) with on-demand UAC when launching Box or controlling an elevated game client; supports **HearthPilot**, **Box DOM (`9222`)**, and **Box OCR**, plus smart on-demand CUDA (`cu132`/`cu128`/`cu124`, GTX 16 through RTX 50 Blackwell). |

---

## Getting Started

### 1. Download & First Launch (Out of the Box)

Download from [Latest Stable Release](https://github.com/xingbofeng/HearthStoneHelm/releases/latest) or [All Releases / Beta Pre-releases](https://github.com/xingbofeng/HearthStoneHelm/releases):

- **macOS Apple Silicon**: Download `HearthStoneHelm-*-arm64.dmg` (or `*-arm64-mac.zip`), drag `HearthStoneHelm.app` into `/Applications`, and launch. If prompted on first launch, grant **Accessibility** and **Screen Recording** under **System Settings → Privacy & Security** to enter the Cockpit (or click **Training only** to skip game permissions).
- **Windows 10 / 11 (`x64`)**: Download `HearthStoneHelm-Setup-*-win-x64.exe` or `HearthStoneHelm-Portable-*-win-x64.exe` and double-click to enter the Cockpit directly as a standard user (UAC is requested on demand only when launching Hearthstone Box or controlling an elevated game window):
  - **HearthPilot Local Model**: Runs directly from `Power.log` without Hearthstone Box (CPU by default; NVIDIA users can install CUDA acceleration on demand from **Model Training**).
  - **Box DOM (port `9222`) / Box OCR**: Install Hearthstone Box separately; includes one-click Launch Box, Validate Regions, Calibrate Regions, Align `1920×1080`, and Box disconnect watchdog recovery.

> Only source developers or users compiling custom C# simulator forks from source need the `.NET 10 SDK`. See [runtime packaging details](CONTEXT.md).

### 2. Daily Autonomous Play & AI Hint

Inside the **Cockpit**:
1. Open *Hearthstone*, navigate to **Traditional Hearthstone → Choose Deck**, and select your deck (or click **Copy** below the deck selector to paste the 30-card deckstring into the game);
2. Verify **Active Engine Source**, **Active Inference Model**, and **Trained Deck** (selecting a single-deck model automatically syncs its matching deck, and live matches automatically follow your real queued deck in `Decks.log`);
3. Click **Start Pilot** for autonomous play or **AI Hint** for the read-only HUD. Press **`Ctrl + Q`** anywhere (or click **Emergency Stop**) to halt all input immediately.

### 3. Local Model Training & Paired Evaluation

Open **Model Training** from the sidebar (or **Training only** on the macOS permissions page):
- **Training**: Online ExIt self-play & offline rollout training, time-budget round scheduling, custom 30-card deckstrings with card-art & full-card hover preview, breakpoint pause/resume, per-round accelerator cache cleanup, and milestone checkpoint pruning.
- **Paired Evaluation**: Held-out seed mirrored seat-swap benchmarks across either the 52-deck pool or a **Targeted Single Deck** (40–500 games), reporting win-rate delta (`pp`), McNemar `p`-value, seat splits, and learning curves.
- **Model Management**: Manage official, locally trained, imported `.pt` weights, zero-code portable `.pt2` bundles, and `.zip` run backups with one-click live deployment and automatic deck sync.

### 4. Custom Models, Portable `.pt2` Bundles & Modded HearthPilot Engines

HearthStoneHelm always keeps the built-in official `HearthPilot` intact while isolating community weights, zero-code portable bundles, and modded C#/Python forks. For the illustrated walkthrough (screenshots, single-deck eval pitfalls, and export CLI):

👉 **[Custom Models & Modded HearthPilot Guide (中文图文指南)](docs/CUSTOM_MODELS.md)**

- **Official-architecture fine-tuned weights**: Import `.pt` or training backup `.zip` in **Model Training → Model Manager**.
- **Custom Python network layers (unchanged C# features)**: Authors export a zero-code portable `.zip` (`portable_model.json` + `.pt2`) via `uv run python scripts/export_portable_model.py ...`; players import directly without switching engines.
- **Custom C# features or simulator forks**: Upload `.zip` or clone from Git (including `/tree/<branch>` URLs) under **Schedule & System → HearthPilot Engine Source** to isolate under `data/custom_pilots/`, auto-restore XMLs offline, and compile `Experiment.dll`. Switch engines or open their source folders directly from the **Cockpit**.

### 5. Third-Party Strategy Integration (Open SDK · MIT)

To drive *Hearthstone* with your own Python bot, rule searcher, RL service, or LLM HTTP endpoint **without depending on HearthPilot, PyTorch, or `.NET`**, build against the MIT-licensed **HearthStoneHelm Open SDK**:

1. **Start from the template**: Copy [`packages/hshelm-strategy-template`](packages/hshelm-strategy-template) (MIT) and implement `StrategyProvider.decide(obs: GameObservation) -> DecisionTrace` in `strategy.py` alongside `hshelm.toml`:
   ```toml
   [strategy]
   id = "my.custom-bot"
   name = "My Custom Strategy"
   version = "0.1.0"
   entrypoint = "strategy:MyStrategy"
   transport = "subprocess"
   modes = ["actuate", "advise"]
   timeout_ms = 4000
   ```
2. **Offline benchmark against FasterStone**:
   ```bash
   uv run python packages/hshelm-strategy-template/eval_sim.py --deck1 打脸法 --deck2 艾雅贼 --seeds 10
   ```
3. **Mount into the desktop app**:
   - Open **Schedule & System → Open SDK · External Strategy Plugins → Manage External Strategies**;
   - Mount a local directory / `.zip` (isolated UTF-8 JSON-Lines subprocess with one-click hot reload) or register a **Remote HTTP** endpoint;
   - Once mounted, **External Strategy (SDK)** appears in the Cockpit's **Decision Mode** selector with automatic anti-rope fallback protection if a plugin times out.

### 6. Pure IPC Engine Lifecycle & Crash Protection

- **Pure Stdio IPC**: Electron spawns the bundled `desktop/engine/rpc_server.py` and communicates strictly over stdio IPC—zero listening TCP ports and zero local firewall/proxy interference.
- **Render Guard**: `desktop/render-guard.cjs` monitors load failures and GPU renderer crashes, surfacing an actionable diagnostic screen with one-click software-rendering fallback.
- **Built-in SQLite Config Persistence**: All settings, strategy selections, and guardrails are persisted atomically via Python's bundled `sqlite3` database (preserved automatically across upgrades with zero concurrent write loss).
- **Accidental-Close Protection**: Closing the window while a match is running hides it to the Dock/tray; closing while idle performs a clean shutdown and terminates all child workers.

---

## Reporting Issues & Diagnostics (Important)

> [!IMPORTANT]
> **Please report bugs, UI detection issues, or gameplay glitches via [GitHub Issues](https://github.com/xingbofeng/HearthStoneHelm/issues/new/choose) using the built-in issue template.**
>
> To help reproduce and fix issues quickly, please always include:
> 1. **Clear description & reproduction steps**: OS (`macOS` / `Windows`), app version, active mode (`HearthPilot` / `Box DOM` / `Box OCR` / `External SDK`), and what happened right before the error.
> 2. **Screenshots**: Capture the HearthStoneHelm UI, any error message, and the *Hearthstone* / Box window state.
> 3. **Exported diagnostic logs**: Use **Schedule & System → Export Diagnostic Logs (.zip)** (or right-click the Windows tray icon → **Open Logs Folder**) and attach the log archive to your issue.

---

## Architecture

![HearthStoneHelm Architecture](assets/architecture.en.png)

The system is organized into four strictly decoupled layers with clean package and license boundaries:

1. **Desktop Shell & Bundled Runtime (`desktop/` + `frontend/`)**: Electron 34 host + React 18 / Ant Design 5 UI speaking portless stdio JSON-RPC to the modular `desktop/engine/` backend, bundled with standalone Python 3.12, PyTorch, `.NET 10` runtime, `render-guard.cjs`, and the adaptive click-through HUD.
2. **Decision & Training Engines (`packages/hshelm-sim-pilot/` + `packages/hshelm-strategies/`)**:
   - `hshelm-sim-pilot`: Pure `vendor/HearthPilot` submodule, isolated custom-engine manager, portable `.pt2` exporter/loader, local ExIt training & paired evaluation service, and `.NET 10` `HsHelmSimHost`;
   - `hshelm-strategies`: Windows Hearthstone Box `9222` CDP DOM / PaddleOCR readers and fast internal anti-rope fallback;
   - Connected via the **MIT-licensed `packages/hshelm-protocol/`** (`GameObservation` / `GameAction` / `DecisionTrace` / `StrategyProvider`), also open to external subprocess / HTTP plugins.
3. **Perception, FSM & Guardian (`packages/hshelm-operator/`)**: Zero PyTorch or `.NET` imports; owns `Power.log` / `Decks.log` perception, battle FSM (`FSM_action`), postcondition confirmation (`RecommendationFlow`), Old Gods / Assemble / Discover / Rewind (`RESET_GAME`) fixes, humanized motion, and the `Resident` watchdog.
4. **OS Platform Adapters (`packages/hshelm-operator/src/hshelm_operator/core/adapters/platform/`)**: Native Apple Silicon macOS drivers (Quartz discovery, `CGEvent` drag, `16:9` & `16:10` letterbox black-bar mapping, Retina `mss` capture, Apple `Vision.framework`, Battle.net auto-reconnect/patch recovery) and Windows Win32 / UAC adapters.

---

## Directory Structure

```text
HearthStoneHelm/
├── README.md / README_EN.md           # Bilingual documentation
├── CONTEXT.md                         # Bundled runtime & packaging specification
├── UPSTREAM.json                      # Pinned upstream commits & hslegend-arriver path_map
├── .gitmodules                        # HearthPilot Git Submodule definition
├── Makefile                           # Unified build, signing, release, test & upstream targets
├── LICENSE                            # AGPL-3.0 combined distribution license
├── pyproject.toml / uv.lock           # Unified uv workspace (Python 3.12) manifest
├── assets/                            # Brand logo, live demo GIF & bilingual architecture diagrams
├── docs/                              # Illustrated guides (CUSTOM_MODELS.md)
├── patches/HearthPilot/               # Ordered *.patch queue for HearthPilot submodule
│
├── desktop/                           # ★ Electron host & portless modular Python engine
│   ├── main.cjs / preload.cjs         #   Host lifecycle, IPC, directory picker & native folder reveal
│   ├── rpc-bridge.cjs                 #   Portless stdio NDJSON JSON-RPC bridge
│   ├── bundled-runtime.cjs            #   Bundled Python / .NET 10 / simulator runtime resolver
│   ├── render-guard.cjs               #   Renderer crash / GPU blank-screen diagnostic & software fallback
│   ├── match-overlay.cjs              #   Adaptive translucent click-through HUD
│   ├── afterPack.cjs                  #   Cross-platform packaging hook (macOS signing / Win bundled runtime & manifest)
│   ├── engine/                        #   Modular portless backend (9 focused modules)
│   │   ├── rpc_server.py              #     stdio NDJSON dispatcher & priority shutdown lane
│   │   ├── automation.py              #     Pilot / AI Hint session orchestration & Box watchdog
│   │   ├── training.py                #     Training, paired evaluation & model import/export endpoints
│   │   ├── settings.py                #     HearthPilot engine switching, risk/humanization & settings
│   │   ├── plugins.py                 #     Open SDK external plugin mount / reload / remove endpoints
│   │   ├── resident.py / schedule.py  #     24/7 Resident watchdog & scheduled start/stop
│   │   └── state.py / system.py       #     Status snapshots, streaming logs & environment probes
│   └── web-dist/ & splash.html        #   Built React + Ant Design 5 bundle
│
├── frontend/                          # ★ React 18 + TypeScript + Ant Design 5 UI
│   ├── src/components/                #   Cockpit (with engine & model switchers), Training Center, HUD, System panels
│   └── tests/                         #   HUD, render-guard, stdio RPC bridge, bundled runtime & card-art tests
│
├── packages/                          # ★ 5 decoupled workspace packages (uv workspace)
│   ├── hshelm-protocol/               #   [MIT] Open strategy contracts (GameObservation / GameAction / StrategyProvider)
│   ├── hshelm-operator/               #   [GPL-3.0] Perception, battle FSM, guardian, viewport & macOS/Win OS adapters
│   ├── hshelm-strategies/             #   [GPL-3.0] Windows Box DOM/OCR strategies & internal anti-rope fallback
│   ├── hshelm-sim-pilot/              #   [AGPL-3.0] HearthPilot bridge, portable .pt2 runtime, custom engines & training service
│   │   ├── dotnet/                    #     HsHelmSimHost (.NET 10 offline simulation host)
│   │   └── vendor/HearthPilot/        #     ◆ [Git Submodule · Pure Upstream] AmazingAmbudance/HearthPilot
│   └── hshelm-strategy-template/      #   [MIT] Minimal third-party strategy template (hshelm.toml / strategy.py / eval_sim.py)
│
├── scripts/                           # ★ Runtime packaging, model export & upstream sync tools
│   ├── build_runtime.py               #   Cross-platform bundled Python / .NET / OCR / VC++ builder
│   ├── cuda_runtime.py                #   Windows smart on-demand CUDA (cu132/cu128/cu124) installer & real GPU verifier
│   ├── smoke_runtime.py               #   Packaged runtime smoke test (Python/PyTorch/model/simulator handshake)
│   ├── export_portable_model.py       #   One-line zero-code portable .pt2 bundle exporter
│   ├── export_sdk_repos.py            #   Standalone license-clean SDK repository exporter
│   ├── env_bootstrap.py               #   Source development environment bootstrapper
│   ├── apply_patches.py / sync_upstream.py / update_pilot.py / replay_pilot.py
│
└── tests/                             # ★ White-box & end-to-end regression suite
    ├── fixtures/                      #   Real Standard ladder Power.log replay fixtures
    ├── test_macos_port_and_pilot.py   #   macOS 16:10/16:9 geometry, mechanics, model-deck sync & live Decks.log follow
    ├── test_sdk_integration_and_packaging.py # Portless stdio RPC, plugin lifecycle, blocked actions & Rewind tests
    ├── test_portable_model.py         #   Portable .pt2 export/load, zero-stride expand & non-aliasing guards
    ├── test_custom_pilot_manager.py   #   Custom engine zip/git import, offline XML restore & isolated switching
    ├── test_training_center.py        #   Training, paired eval, pause/resume, cache cleanup & model manager tests
    ├── test_bundled_runtime.py        #   Bundled runtime isolation, CUDA fallback & upgrade checks
    └── test_windows_modes.py / test_upstream_tooling.py / test_battle_flow_bugfixes.py ...
```

---

## Development, Build & Upstream Sync

### 1. Run from Source

Prerequisites: [uv](https://docs.astral.sh/uv/) (manages Python 3.12), `.NET 10 SDK (>= 10.0.402)`, Node.js 22+, and `pnpm 8+` (Windows bundled-runtime packaging also uses x64 VC++ redistributable DLLs from Visual Studio 2026).

```bash
# 1. Clone with submodules
git clone --recursive https://github.com/xingbofeng/HearthStoneHelm.git
cd HearthStoneHelm
make submodule-init

# 2. Bootstrap Python dependencies, build FasterStone & fetch default checkpoint
uv run --no-project --python 3.12 scripts/env_bootstrap.py --mirror official

# 3. Install UI/Electron deps, build web bundle & start Electron (portless stdio RPC)
pnpm --dir frontend install --frozen-lockfile
pnpm --dir desktop install --frozen-lockfile
pnpm --dir desktop run build:web
pnpm --dir desktop start
```

Diagnostics & test commands:

```bash
# OS permission & environment self-check
uv run python -m hshelm_operator.guardian.selfcheck

# Offline Power.log neural inference replay
uv run python scripts/replay_pilot.py

# Full Python + Frontend/Desktop tests + web build check
make test

# Local persistent-signed macOS build, install & launch
make run-mac
```

### 2. `Makefile` Target Reference

| Category | Targets | Description |
| :--- | :--- | :--- |
| **Test & Check** | `make test` / `make signing-info` | Runs Python pytest (`test-py`), frontend/desktop tests (`test-fe`), web build (`web`), or inspects macOS signing identity |
| **Local macOS** | `make build-mac-local` / `make install-mac` / `make run-mac` | Deep-signs with local `Apple Development` cert (preserving macOS TCC grants), installs to `/Applications`, and launches |
| **Local macOS** | `make dmg-mac-local` / `make reset-mac-tcc` | Packages local bundled DMG/ZIP, or resets macOS TCC permissions to test fresh onboarding |
| **Remote CI macOS** | `make release-mac` / `make ci-mac` | Signed CI release pipeline (forbids ad-hoc unless `ALLOW_ADHOC_RELEASE=1` is set) |
| **Local Windows** | `make pack-win-local` / `make build-win-local` / `make run-win` | Local Windows unpacked / NSIS Setup / Portable builds with automatic `asInvoker` (on-demand UAC) manifest check |
| **Remote CI Windows** | `make release-win` / `make ci-win` | Full Windows test, build, manifest verification & `SHA256SUMS.txt` generation |
| **Upstream Sync** | `make upstream-check` / `make sync-pilot` / `make sync-arriver-dry` / `make sync-arriver` | Checks and syncs `HearthPilot` submodule & Gitee `hslegend-arriver` 3-way merges |
| **Cleanup** | `make clean` | Cleans `frontend/dist`, `desktop/web-dist`, `desktop/release`, and `dist/` |

### 3. Dual-Upstream Sync & Pre-Release CI

[`UPSTREAM.json`](UPSTREAM.json) pins both upstreams:
- **`packages/hshelm-sim-pilot/vendor/HearthPilot/`** ([`AmazingAmbudance/HearthPilot`](https://github.com/AmazingAmbudance/HearthPilot)): Pure Git Submodule + ordered patch queue in [`patches/HearthPilot/`](patches/HearthPilot/README.md).
- **`hslegend-arriver`** ([`donaldyip/hslegend-arriver`](https://gitee.com/donaldyip/hslegend-arriver)): Mapped via `UPSTREAM.json`'s `path_map` directly onto `packages/hshelm-operator/`, `packages/hshelm-strategies/`, and `packages/hshelm-sim-pilot/` for `git merge-file` 3-way merges.

```bash
make upstream-check
make sync-pilot       # Updates packages/hshelm-sim-pilot/vendor/HearthPilot + replays patches
make sync-arriver-dry # Previews 3-way merge via UPSTREAM.json path_map
make sync-arriver     # Executes 3-way merge into packages/
```

> **Automated Pre-Release Workflow**: [`.github/workflows/release.yml`](.github/workflows/release.yml) automatically detects pre-release SemVer tags (e.g. `v1.4.0-beta.1`, `v1.4.0-rc.1`), publishes them as GitHub **Pre-releases** (leaving Stable `Latest` untouched), and binds `target_commitish` to the exact built commit.

---

## Reference Projects & Acknowledgements

| Project | Repository | Reference Version / Commit | Role & Contribution |
| :--- | :--- | :--- | :--- |
| **HearthPilot** | [AmazingAmbudance/HearthPilot](https://github.com/AmazingAmbudance/HearthPilot) | Commit `f417243` · Release `V6` · Patch `37.2.2`<br/>Checkpoint `hearthpilot-r12a-eotv3-mild-18k.pt` | Strategy & neural-search inference engine (`.NET 10` search worker, `AutoStoneNet`, 52 Standard decks & `Power.log` tracker) |
| **HSLegendArriver (original Arriver)** | [donaldyip/hslegend-arriver (Gitee)](https://gitee.com/donaldyip/hslegend-arriver) | Tag `v2026.12.14` · Commit `f55b499` | Operation layer upstream baseline (battle FSM, Box DOM/OCR execution, postcondition checks & Resident watchdog) |
| **HSArriver-Moyu** | [tomoe1-1/HSArriver-Moyu](https://github.com/tomoe1-1/HSArriver-Moyu) | Tag `v2026.11.10` · Commit `4a8ced1` | Reference for postcondition confirmation, Old Gods / Assemble / Discover / Rewind fixes, motion & surrender rules |
| **AutoHS** | [learnerLj/AutoHS](https://github.com/learnerLj/AutoHS)<br/>[Yiyuan-Dong/AutoHS](https://github.com/Yiyuan-Dong/AutoHS) | Commit `3becbf3` | Early FSM lineage and macOS native adaptation references (Quartz, Unity drag & Apple Vision OCR) |
| **FasterStone / SoloStone** | [KeyStarr/SoloStone](https://github.com/KeyStarr/SoloStone) | Commit `8f58654` | High-speed Copy-on-Write offline *Hearthstone* rules simulation baseline |
| **SabberStone & HearthDb** | [HearthSim/SabberStone](https://github.com/HearthSim/SabberStone)<br/>[HearthSim/HearthDb](https://github.com/HearthSim/HearthDb) | Commit `1db6e27` | Core C# *Hearthstone* entity/task model and card database foundation |

Sincere thanks to **AmazingAmbudance**, **Donald-Yip**, **tomoe1-1**, **Yiyuan-Dong**, **learnerLj**, **KeyStarr**, and all **HearthSim** contributors.

> **Disclaimer**: *Hearthstone* and *Blizzard* names, icons, and trademarks are the property of Blizzard Entertainment, Inc. or their respective owners. This project is independent of and not endorsed by Blizzard Entertainment.

---

## License

HearthStoneHelm maintains clean layered open-source licensing:

- **Open Strategy Protocol & Starter Template (`packages/hshelm-protocol/`, `packages/hshelm-strategy-template/`)**: **MIT License** — third-party strategy authors may build and distribute open-source or closed-source plugins freely;
- **Operation & Box Strategy Layers (`packages/hshelm-operator/`, `packages/hshelm-strategies/`)**: **GNU General Public License v3.0 (`GPL-3.0`)**;
- **Simulation & Neural Inference Layer (`packages/hshelm-sim-pilot/` / `HearthPilot` / `FasterStone`)**: **GNU Affero General Public License v3.0 (`AGPL-3.0`)**;
- In accordance with Section 13 of `GPL-3.0` and `AGPL-3.0`, the combined desktop distribution is licensed under **[GNU Affero General Public License v3.0 (AGPL-3.0)](LICENSE)** while preserving all upstream copyright and license notices.
