"""Desktop engine Arena automation & read-only draft helper service."""

from __future__ import annotations

import os
import sys
import threading
import time
import traceback
from typing import Any, Optional

from hshelm_operator.actuator.arena_runner import ArenaAutomationRunner, ArenaRunConfig
from hshelm_operator.perception import config as cfg_mod
from hshelm_operator.perception import hs_logging
from hshelm_operator.perception.arena_vision import ArenaVisionPerceiver
from hshelm_operator.runtime import sdk_host
from hshelm_strategies.arena import default_arena_stats_feed

from . import resident, settings, state

UNDERGROUND_ENABLED: bool = False

DEFAULT_ARENA_CONFIG: dict[str, Any] = {
    "arena_mode": "normal",  # "normal" | "underground" (underground disabled for now)
    "draft_source": "hsreplay",  # "hsreplay" | "hsbox" (hsbox is Windows-only)
    "auto_battle": False,
    "auto_new_ticket": False,
    "auto_buy_ticket_gold": False,
    "combat_strategy": "rule:midrange",
}

BUILTIN_ARENA_COMBAT_STRATEGIES: tuple[dict[str, str], ...] = (
    {"key": "rule:midrange", "label": "内置通用 · 中速控场（推荐竞技场随机构筑）"},
    {"key": "rule:tempo", "label": "内置通用 · 节奏抢先（高场攻与站场优先）"},
    {"key": "rule:aggro", "label": "内置通用 · 激进快攻（直伤与抢血优先）"},
    {"key": "rule:control", "label": "内置通用 · 稳健解场（优势交换与保血优先）"},
)

_ARENA_LOCK = threading.RLock()
_ARENA_RUNNER: Optional[ArenaAutomationRunner] = None
_ARENA_THREAD: Optional[threading.Thread] = None
_ARENA_STARTING: bool = False
_ARENA_LAST_SNAPSHOT: Optional[dict[str, Any]] = None
_ARENA_LAST_ERROR: Optional[str] = None
_STATS_WARMING_LOCK = threading.Lock()
_STATS_WARMING: bool = False


class IdleDraftPreview:
    """Refresh the hint from the foreground game without blocking status or sending input."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._window: Optional[tuple[int, ...]] = None
        self._phase: Optional[str] = None
        self._observed_at = 0.0
        self._pending = False
        self._vision = ArenaVisionPerceiver()

    def poll(self, window: Optional[dict[str, Any]]) -> Optional[str]:
        key = tuple(window[k] for k in ("x", "y", "width", "height")) if window else None
        with self._lock:
            if self._window != key:
                self._window = key
                self._phase = None
                self._observed_at = 0.0
            token = self._window
            if token is None:
                return None
            age = time.monotonic() - self._observed_at
            phase = self._phase if age < 4.0 else None
            if age < 2.0 or self._pending:
                return phase
            self._pending = True

        def probe() -> None:
            from hshelm_operator.actuator import battle_entry

            observed = None
            try:
                frame, _ = battle_entry.capture_client_frame()
                observed = self._vision.draft_sidebar_phase(frame) if frame is not None else None
            except Exception:
                pass  # The hint is optional when capture or OCR is unavailable.
            finally:
                with self._lock:
                    if self._window is token:
                        self._phase = observed
                        self._observed_at = time.monotonic()
                    self._pending = False

        try:
            threading.Thread(target=probe, name="arena-draft-preview", daemon=True).start()
        except RuntimeError:
            with self._lock:
                self._pending = False
                self._observed_at = time.monotonic()
        return phase


idle_draft_preview = IdleDraftPreview()


def arena_capabilities() -> dict[str, bool]:
    """Platform & rollout capability gates for Arena mode."""
    is_win = sys.platform == "win32"
    return {
        "underground_enabled": UNDERGROUND_ENABLED,
        "auto_battle_enabled": is_win,
        "hsbox_draft_enabled": is_win,
    }


def draft_source_options() -> list[dict[str, Any]]:
    """Return Arena draft data source options (`hsreplay` on all platforms, `hsbox` on Windows only)."""
    is_win = sys.platform == "win32"
    return [
        {
            "key": "hsreplay",
            "label": "HSReplay 公开数据",
            "disabled": False,
            "hint": "基于 HSReplay 公开胜率接口与曲线协同评分（macOS / Windows 通用）",
        },
        {
            "key": "hsbox",
            "label": "网易炉石盒子 (DOM)" if is_win else "网易炉石盒子（仅 Windows）",
            "disabled": not is_win,
            "hint": (
                "通过网易炉石盒子 DOM / 推荐接口辅助选牌（Windows 调试支持）"
                if is_win
                else "macOS 端仅支持 HSReplay 公开数据"
            ),
        },
    ]


def combat_strategy_options() -> list[dict[str, str]]:
    """Return cross-platform combat strategies compatible with arbitrary drafted Arena decks."""
    options: list[dict[str, str]] = []
    seen: set[str] = set()

    if sys.platform == "win32":
        options.append({"key": "hsbox", "label": "网易炉石盒子（DOM / OCR 实时推荐）"})
        seen.add("hsbox")

    for item in BUILTIN_ARENA_COMBAT_STRATEGIES:
        if item["key"] not in seen:
            options.append(dict(item))
            seen.add(item["key"])

    try:
        for opt in cfg_mod.strategy_options():
            key = str(opt.get("key") or "").strip()
            if not key or key in seen:
                continue
            if key.startswith(("ext:", "http:")):
                options.append({"key": key, "label": f"外部 SDK · {opt.get('label') or key}"})
                seen.add(key)
    except Exception:
        pass
    return options


def _sanitize_arena_config(raw: Any) -> dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    caps = arena_capabilities()

    mode_raw = str(src.get("arena_mode") or DEFAULT_ARENA_CONFIG["arena_mode"]).strip().lower()
    if caps["underground_enabled"]:
        arena_mode = "underground" if mode_raw == "underground" else "normal"
    else:
        arena_mode = "normal"

    source_raw = str(src.get("draft_source") or DEFAULT_ARENA_CONFIG["draft_source"]).strip().lower()
    if caps["hsbox_draft_enabled"] and source_raw == "hsbox":
        draft_source = "hsbox"
    else:
        draft_source = "hsreplay"

    raw_auto_battle = state.as_bool(src.get("auto_battle", DEFAULT_ARENA_CONFIG["auto_battle"]))
    auto_battle = raw_auto_battle if caps["auto_battle_enabled"] else False
    auto_new_ticket = state.as_bool(src.get("auto_new_ticket", DEFAULT_ARENA_CONFIG["auto_new_ticket"]))
    auto_buy_ticket_gold = (
        state.as_bool(src.get("auto_buy_ticket_gold", DEFAULT_ARENA_CONFIG["auto_buy_ticket_gold"]))
        if auto_new_ticket
        else False
    )
    combat_strategy = str(src.get("combat_strategy") or DEFAULT_ARENA_CONFIG["combat_strategy"]).strip()

    valid_keys = {item["key"] for item in combat_strategy_options()}
    if combat_strategy not in valid_keys and not sdk_host.is_sdk_strategy_key(combat_strategy):
        if not combat_strategy.startswith("hearthpilot:"):
            combat_strategy = "hsbox" if sys.platform == "win32" else "rule:midrange"

    return {
        "arena_mode": arena_mode,
        "draft_source": draft_source,
        "auto_battle": auto_battle,
        "auto_new_ticket": auto_new_ticket,
        "auto_buy_ticket_gold": auto_buy_ticket_gold,
        "combat_strategy": combat_strategy,
    }


def load_arena_config(cfg: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    full = cfg if isinstance(cfg, dict) else state.load_config()
    return _sanitize_arena_config(full.get("arena"))


def is_arena_busy() -> bool:
    with _ARENA_LOCK:
        return bool(_ARENA_STARTING or (_ARENA_THREAD is not None and _ARENA_THREAD.is_alive()))


def _ensure_stats_warmed_async() -> None:
    global _STATS_WARMING
    feed = default_arena_stats_feed()
    cached = feed.snapshot(allow_network=False)
    if cached is not None and feed.is_fresh(cached):
        return
    with _STATS_WARMING_LOCK:
        if _STATS_WARMING:
            return
        _STATS_WARMING = True

    def _worker() -> None:
        global _STATS_WARMING
        try:
            feed.snapshot(allow_network=True)
        except Exception:
            pass
        finally:
            with _STATS_WARMING_LOCK:
                _STATS_WARMING = False

    threading.Thread(target=_worker, name="hs-arena-stats-warm", daemon=True).start()


def arena_brief_snapshot() -> dict[str, Any]:
    """Fast, lock-minimal Arena summary embedded inside `/api/status`."""
    with _ARENA_LOCK:
        runner = _ARENA_RUNNER
        running = bool(_ARENA_THREAD is not None and _ARENA_THREAD.is_alive())
        starting = _ARENA_STARTING
        last_snap = _ARENA_LAST_SNAPSHOT
        last_err = _ARENA_LAST_ERROR

    arena_cfg = load_arena_config()
    snap = runner.snapshot() if ((running or starting) and runner is not None) else last_snap
    if not snap:
        return {
            "running": running,
            "starting": starting,
            "advising_only": False,
            "stage": "initializing" if starting else "idle",
            "stage_label": "启动中…" if starting else "待机",
            "arena_mode": arena_cfg["arena_mode"],
            "draft_source": arena_cfg["draft_source"],
            "hero_class": "",
            "hero_class_zh": "",
            "drafted_count": 0,
            "matches_played": 0,
            "matches_won": 0,
            "last_error": last_err,
        }
    draft_overlay = None
    decision = snap.get("last_decision")
    sidebar_phase = snap.get("draft_sidebar_phase")
    stage = str(snap.get("stage") or "idle")
    if (running or starting) and sidebar_phase:
        evaluated = (
            decision["evaluations"]
            if snap.get("draft_visible") and decision and decision["phase"] == sidebar_phase else ()
        )
        draft_overlay = {
            "phase": sidebar_phase,
            "cards": [
                {
                    **{key: ev[key] for key in (
                        "slot", "name_zh", "base_winrate", "sample_games", "final_score", "chosen",
                    )},
                    "base_score": ev.get("base_score"),
                    "curve_delta": ev.get("curve_delta", 0.0),
                    "synergy_delta": ev.get("synergy_delta", 0.0),
                    "fit_notes": list(ev.get("fit_notes") or ()),
                    "class_rank": ev.get("class_rank"),
                    "package_cards": list(ev.get("package_cards") or ()),
                    "cost": ev.get("cost"),
                    "source": ev.get("source") or "public_stats",
                    "win_rate_metric": ev.get("win_rate_metric") or "drawn",
                    "data_source_note": ev.get("data_source_note") or "",
                }
                for ev in evaluated
            ],
        }
        if int(snap.get("drafted_count") or 0) > 0 and snap.get("mana_curve"):
            draft_overlay["mana_curve"] = snap["mana_curve"]
    elif stage in ("ticket_entry", "awaiting_manual_entry") and running:
        draft_overlay = {"phase": "TICKET_ENTRY", "cards": []}
    elif starting or (running and stage in ("initializing", "launching_hs", "main_menu", "mode_select")):
        draft_overlay = {"phase": "ENTERING", "cards": []}
    return {
        "running": running,
        "starting": starting,
        "advising_only": bool(snap.get("advising_only")) if running else False,
        "stage": stage,
        "stage_label": str(snap.get("stage_label") or "待机"),
        "stage_note": str(snap.get("stage_note") or ""),
        "arena_mode": str(snap.get("arena_mode") or arena_cfg["arena_mode"]),
        "draft_source": str(snap.get("draft_source") or arena_cfg["draft_source"]),
        "hero_class": str(snap.get("hero_class") or ""),
        "hero_class_zh": str(snap.get("hero_class_zh") or ""),
        "drafted_count": int(snap.get("drafted_count") or 0),
        "matches_played": int(snap.get("matches_played") or 0),
        "matches_won": int(snap.get("matches_won") or 0),
        "last_error": last_err,
        "stopped_reason": str(snap.get("stopped_reason") or ""),
        "draft_overlay": draft_overlay,
    }


def api_arena_status() -> dict[str, Any]:
    """Return full Arena cockpit snapshot (`/api/arena/status`)."""
    _ensure_stats_warmed_async()
    feed = default_arena_stats_feed()
    with _ARENA_LOCK:
        runner = _ARENA_RUNNER
        running = bool(_ARENA_THREAD is not None and _ARENA_THREAD.is_alive())
        starting = _ARENA_STARTING
        last_snap = _ARENA_LAST_SNAPSHOT
        last_err = _ARENA_LAST_ERROR
        warming = _STATS_WARMING

    cfg = load_arena_config()
    live_snap = runner.snapshot() if (running and runner is not None) else last_snap
    pub_stats = feed.status_dict(allow_network=False)
    pub_stats["warming"] = bool(warming and not pub_stats.get("loaded"))
    return {
        "ok": True,
        "running": running,
        "starting": starting,
        "advising_only": bool(live_snap.get("advising_only")) if (running and live_snap) else False,
        "config": cfg,
        "capabilities": arena_capabilities(),
        "draft_source_options": draft_source_options(),
        "combat_strategy_options": combat_strategy_options(),
        "runner": live_snap,
        "public_stats": pub_stats,
        "last_error": last_err,
    }


def api_arena_save_config(body: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Persist Arena configuration under `ui_config.json["arena"]` (`/api/arena/config`)."""
    payload = body if isinstance(body, dict) else {}
    try:
        with state.CTRL.lock, cfg_mod._UI_CONFIG_LOCK:
            cfg, failed = cfg_mod._read_ui_config_file(state.CONFIG_PATH)
            if failed:
                return {"ok": False, "error": "无法读取现有配置，已保留原文件。"}
            clean = _sanitize_arena_config({**load_arena_config(cfg), **payload})
            cfg_mod.update_ui_config_keys({"arena": clean}, state.CONFIG_PATH)
    except Exception as exc:
        return {"ok": False, "error": f"保存竞技场配置失败：{exc}"}
    return {
        "ok": True,
        "config": clean,
        "message": "竞技场挂机配置已保存",
    }


def api_arena_refresh_stats(body: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Force-refresh HSReplay public Arena stats and update local cache (`/api/arena/stats/refresh`)."""
    del body
    feed = default_arena_stats_feed()
    try:
        snap = feed.refresh(force=True)
        state.log(
            "SYS",
            f"[竞技场] 已刷新公开竞技场胜率库：{len(snap.pool_card_ids)} 张当期卡牌、{len(snap.legendary_packages)} 组传说组合包。",
        )
        return {
            "ok": True,
            "public_stats": feed.status_dict(allow_network=False),
            "message": f"已刷新公开胜率库（{len(snap.pool_card_ids)} 张卡牌 / {len(snap.legendary_packages)} 组传说包）",
        }
    except Exception as exc:
        err_msg = f"刷新公开竞技场数据失败：{exc}"
        state.log("WARN", f"[竞技场] {err_msg}")
        return {
            "ok": False,
            "error": err_msg,
            "public_stats": feed.status_dict(allow_network=False),
        }


def api_arena_start(body: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Start Arena automation or read-only Arena draft helper (`/api/arena/start`)."""
    global _ARENA_RUNNER, _ARENA_THREAD, _ARENA_STARTING, _ARENA_LAST_ERROR
    from . import automation

    payload = body if isinstance(body, dict) else {}
    advising_only = state.as_bool(payload.get("advising_only", False))

    # If a previous Arena runner was just cancelled (e.g. Ctrl+Q), wait briefly for teardown so instant restart succeeds.
    prev_stopping_thread: Optional[threading.Thread] = None
    with _ARENA_LOCK:
        if (
            _ARENA_THREAD is not None
            and _ARENA_THREAD.is_alive()
            and _ARENA_RUNNER is not None
            and _ARENA_RUNNER.stop_requested
        ):
            prev_stopping_thread = _ARENA_THREAD
    if prev_stopping_thread is not None:
        prev_stopping_thread.join(timeout=1.5)

    with state.CTRL.lock, _ARENA_LOCK:
        if state.CTRL.automation_thread is not None or state.CTRL.starting:
            return {"ok": False, "error": "天梯对战挂机正在运行中，请先停止天梯挂机。"}
        if state.CTRL.advisor is not None:
            return {"ok": False, "error": "天梯只读 AI 提示正在运行中，请先关闭只读推荐。"}
        if _ARENA_STARTING or (_ARENA_THREAD is not None and _ARENA_THREAD.is_alive()):
            return {"ok": False, "error": "竞技场任务已经在运行中。"}

        if (state.CTRL.schedule.get("start") or state.ENTER_STATE.get("running")
                or state.RESTART_STATE.get("running") or resident.is_arm_running()
                or automation.manual_input_busy()):
            return {"ok": False, "error": "天梯定时任务或手动操作尚未结束，请先取消或等待完成。"}

        # Platform & rollout capability guards (checked on raw payload before coercion)
        caps = arena_capabilities()
        req_mode = str(payload.get("arena_mode") or "").strip().lower()
        if req_mode == "underground" and not caps["underground_enabled"]:
            return {"ok": False, "error": "地下竞技场暂不开放，当前仅支持普通竞技场。"}
        req_source = str(payload.get("draft_source") or "").strip().lower()
        if req_source == "hsbox" and not caps["hsbox_draft_enabled"]:
            return {"ok": False, "error": "macOS 端仅支持 HSReplay 公开数据，网易炉石盒子选牌源仅支持 Windows。"}
        if not advising_only and "auto_battle" in payload and state.as_bool(payload.get("auto_battle")) and not caps["auto_battle_enabled"]:
            return {"ok": False, "error": "macOS 端暂不开放竞技场自动对战，当前仅支持自动选牌与只读选牌助手。"}

        # Start options are session-local. Only /arena/config can grant ticket consent.
        cfg = state.load_config()
        saved = load_arena_config(cfg)
        arena_cfg = _sanitize_arena_config({**saved, **payload})
        if arena_cfg["auto_new_ticket"] and (
            not saved["auto_new_ticket"] or arena_cfg["arena_mode"] != saved["arena_mode"]
        ):
            return {"ok": False, "error": "当前模式的自动开票尚未授权，请先保存竞技场模式和通票设置。"}
        if arena_cfg["auto_buy_ticket_gold"] and (
            not saved["auto_buy_ticket_gold"] or arena_cfg["arena_mode"] != saved["arena_mode"]
        ):
            return {"ok": False, "error": "当前模式的自动金币购票尚未授权，请先保存金币购票设置。"}

        name = str(cfg.get("name") or "").strip()
        log_root = str(cfg.get("log_root") or "").strip()

        # When auto_battle is active in operation mode, Power.log & BattleTag are required for combat FSM
        if not advising_only and arena_cfg["auto_battle"]:
            if not name:
                return {"ok": False, "error": "开启「选牌后自动对战」前，请先填写并保存战网昵称。"}
            if not log_root:
                return {"ok": False, "error": "开启「选牌后自动对战」前，请先填写炉石日志目录。"}
            if not os.path.isdir(log_root):
                return {"ok": False, "error": f"炉石日志目录不存在：{log_root}"}

        if not advising_only and arena_cfg["auto_battle"]:
            valid_combat_keys = {item["key"] for item in combat_strategy_options()}
            if arena_cfg["combat_strategy"] not in valid_combat_keys:
                return {
                    "ok": False,
                    "error": f"所选竞技场出牌策略当前不可用或未挂载：{arena_cfg['combat_strategy']}，请重新选择出牌策略。",
                }

        if not advising_only and sys.platform == "win32" and not state.IS_ADMIN:
            hs_elev = state.is_process_elevated("Hearthstone.exe")
            box_elev = state.is_process_elevated("HSAng.exe")
            if hs_elev is True:
                return {
                    "ok": False,
                    "need_elevation": True,
                    "error": "检测到《炉石传说》正以管理员身份运行，受 Windows UIPI 限制，请先以管理员身份重启客户端后再开始竞技场挂机。",
                }
            if arena_cfg["auto_battle"] and arena_cfg["combat_strategy"] == "hsbox" and box_elev is True:
                return {
                    "ok": False,
                    "need_elevation": True,
                    "error": "网易炉石盒子（HSAng.exe）以管理员权限运行，请以管理员身份重启客户端后再使用盒子策略。",
                }

        if (
            not advising_only
            and arena_cfg["auto_battle"]
            and arena_cfg["combat_strategy"] == "hsbox"
            and sys.platform == "win32"
        ):
            from hshelm_strategies.hsbox.box_api.health import box_health, box_health_error

            err = box_health_error(box_health(force=True))
            if err:
                return {"ok": False, "error": err}

        if name or log_root:
            try:
                state.apply_constants(name, log_root)
            except Exception:
                pass

        run_cfg = ArenaRunConfig(
            arena_mode=arena_cfg["arena_mode"],
            draft_source=str(arena_cfg["draft_source"]),
            auto_battle=bool(arena_cfg["auto_battle"]),
            auto_new_ticket=bool(arena_cfg["auto_new_ticket"]),
            auto_buy_ticket_gold=bool(arena_cfg["auto_buy_ticket_gold"]),
            combat_strategy=str(arena_cfg["combat_strategy"]),
            advising_only=advising_only,
            log_root=log_root if (log_root and os.path.isdir(log_root)) else "",
            player_name=name,
        )
        runner = ArenaAutomationRunner(
            run_cfg,
            logger=lambda lvl, msg: state.log(lvl, msg),
        )
        if not advising_only:
            from hshelm_operator.actuator import battle_entry
            battle_entry.clear_cancel()
        _ARENA_RUNNER = runner
        _ARENA_LAST_ERROR = None
        _ARENA_STARTING = True

    def _worker() -> None:
        global _ARENA_THREAD, _ARENA_STARTING, _ARENA_LAST_SNAPSHOT, _ARENA_LAST_ERROR
        com_ready = False
        if sys.platform == "win32":
            try:
                import pythoncom

                pythoncom.CoInitialize()
                com_ready = True
            except Exception:
                pass
        with _ARENA_LOCK:
            _ARENA_STARTING = False
        try:
            final_snap = runner.run()
            with _ARENA_LOCK:
                _ARENA_LAST_SNAPSHOT = final_snap
        except Exception as exc:
            tb = traceback.format_exc()
            hs_logging.log_exception("竞技场线程未捕获异常", emit_fn=state.log)
            for ln in tb.rstrip().splitlines():
                state.log("ERROR", "  " + ln)
            with _ARENA_LOCK:
                _ARENA_LAST_ERROR = f"竞技场运行异常：{exc}"
                _ARENA_LAST_SNAPSHOT = runner.snapshot()
        finally:
            if not advising_only:
                state.stdout_capture_stop()
            with _ARENA_LOCK:
                _ARENA_THREAD = None
                _ARENA_STARTING = False
            if com_ready:
                try:
                    import pythoncom

                    pythoncom.CoUninitialize()
                except Exception:
                    pass

    captured = False
    try:
        _ensure_stats_warmed_async()
        if not state.CTRL.hotkey_registered:
            automation.register_hotkey()
        if not advising_only:
            resident.note_automation_started()
            settings.stop_calibration()
            state.ensure_macos_awake()
            state.stdout_capture_start()
            captured = True
        t = threading.Thread(target=_worker, name="hs-arena", daemon=True)
        with _ARENA_LOCK:
            _ARENA_THREAD = t
        t.start()
    except Exception as exc:
        if captured:
            state.stdout_capture_stop()
        with _ARENA_LOCK:
            _ARENA_THREAD = None
            _ARENA_RUNNER = None
            _ARENA_STARTING = False
            _ARENA_LAST_ERROR = f"竞技场启动失败：{exc}"
        return {"ok": False, "error": _ARENA_LAST_ERROR}

    mode_label = "地下竞技场" if arena_cfg["arena_mode"] == "underground" else "普通竞技场"
    msg = (
        f"已开启竞技场只读选牌助手（{mode_label}）"
        if advising_only
        else (
            f"已启动竞技场自动选牌与挂机（{mode_label}）"
            if arena_cfg["auto_battle"]
            else f"已启动竞技场自动选牌（{mode_label}）"
        )
    )
    return {"ok": True, "message": msg, "status": api_arena_status()}


def api_arena_stop(body: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Stop Arena automation or toggle stop-after-game (`/api/arena/stop`)."""
    payload = body if isinstance(body, dict) else {}
    mode = str(payload.get("mode") or "now").strip()

    with _ARENA_LOCK:
        runner = _ARENA_RUNNER
        running = is_arena_busy()

    if not running or runner is None:
        return {"ok": False, "error": "当前没有正在运行的竞技场任务。"}

    if mode == "after_game":
        runner.request_stop_after_game(True)
        state.log("WARN", "[竞技场] 已设置：当前竞技场对局结束后自动停止。")
        return {"ok": True, "message": "已设置本局竞技场对战结束后停止"}

    if mode == "cancel_after_game":
        runner.request_stop_after_game(False)
        state.log("SYS", "[竞技场] 已取消本局后停止，竞技场挂机将继续运行。")
        return {"ok": True, "message": "已取消本局后停止"}

    _interrupt_arena_runner(runner, reason="user_immediate")
    state.log("WARN", "[竞技场] 已发送立即停止指令。")
    return {"ok": True, "message": "正在停止竞技场任务…"}


def _interrupt_arena_runner(runner: ArenaAutomationRunner, *, reason: str) -> None:
    try:
        runner.request_stop(reason=reason)
    except Exception as exc:
        state.log("WARN", f"竞技场战斗停止信号发送失败：{exc}")
    if not runner.config.advising_only:
        try:
            from hshelm_operator.actuator import battle_entry
            battle_entry.request_cancel()
        except Exception as exc:
            state.log("WARN", f"竞技场启动流程取消失败：{exc}")


def cancel_arena_if_running(reason: str = "user_cancel") -> Optional[str]:
    """Emergency cancel hook called by `/api/cancel` (`Ctrl+Q`) and graceful shutdown."""
    with _ARENA_LOCK:
        runner = _ARENA_RUNNER
        if not is_arena_busy() or runner is None:
            return None
        advising_only = bool(runner.config.advising_only)
        _interrupt_arena_runner(runner, reason=reason)
    return "竞技场只读选牌助手" if advising_only else "竞技场自动选牌/挂机"
