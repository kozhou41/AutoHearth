"""Dual-platform (macOS + Windows) Arena auto-draft and auto-battle state machine runner.

Lifecycle covered:
1. Ensure `[Arena]` logging in `log.config` + warm up public HSReplay stats & platform OCR.
2. Launch or focus Hearthstone client.
3. Navigate Main Menu -> Arena Mode (`普通竞技场` / `地下竞技场`) -> Ticket Entry (gated by `auto_new_ticket`).
4. Hero Pick (`选英雄` + confirmation dialog) -> 1st-pick Legendary Package Group (`选传说` 1+3 bundle)
   -> 29× Card Picks (`选卡牌`) -> Underground Post-Loss Redraft (`5 抓补牌 + 35 剔 5`).
5. Ready-Up (`点开始`): either stop cleanly after 30/30 draft (`auto_battle=False`) or click Start and
   hand off combat to `fsm_action` with a non-destructive `runtime_strategy_override` (`rule:midrange`,
   `rule:tempo`, `hsbox`, or external SDK plugin) before returning to Arena post-game.
6. Read-only Draft Helper mode (`advising_only=True`): live 3-candidate evaluation & curve tracking without
   touching the mouse.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import chain
from typing import Any, Callable, Optional

from hshelm_protocol import (
    ArenaDraftProvider,
    ArenaMode,
    DraftCandidate,
    DraftDecision,
    DraftObservation,
    DraftPhase,
)
from hshelm_strategies.arena import HsReplayArenaStatsFeed, PublicArenaDraftStrategy, default_arena_stats_feed

from ..perception.arena_log import (
    ArenaLogTracker,
    arena_power_updates,
    ensure_arena_log_config,
    has_unfinished_power_game,
)
from ..perception.power_log import find_latest_session_dir
from ..perception.arena_vision import (
    HERO_CONFIRM_DEFAULT_POINT,
    SLOT_DEFAULT_POINTS,
    ArenaScreenPerception,
    ArenaVisionPerceiver,
)
from ..perception.card_catalog import CardCatalog, class_label, default_catalog


DRAFT_OVERLAY_PHASES = frozenset({"HERO_PICK", "LEGENDARY_PACKAGE_PICK", "CARD_PICK", "REDRAFT_PICK"})
DRAFT_OVERLAY_TTL = 4.5


@dataclass
class ArenaRunConfig:
    """Runtime configuration for an Arena automation or read-only draft advisor session."""

    arena_mode: ArenaMode = "underground"
    draft_source: str = "hsreplay"
    auto_battle: bool = True
    auto_new_ticket: bool = False
    auto_buy_ticket_gold: bool = False
    combat_strategy: str = "rule:midrange"
    advising_only: bool = False
    stability_frames: int = 2
    poll_interval_sec: float = 0.65
    log_root: str = ""
    player_name: str = ""


def compute_mana_curve(card_ids: list[str] | tuple[str, ...], catalog: Optional[CardCatalog] = None) -> dict[str, int]:
    """Compute `{ '0': n0, '1': n1, ..., '7+': n7 }` mana histogram from drafted card IDs."""
    bins = {str(i): 0 for i in range(7)}
    bins["7+"] = 0
    cat = catalog or default_catalog()
    raw_db = cat.raw_cards_dict() if cat is not None else {}
    for cid in card_ids:
        meta = raw_db.get(cid) or {}
        cost_raw = meta.get("cost")
        if cost_raw is None:
            continue
        try:
            cost = max(0, int(cost_raw))
        except (TypeError, ValueError):
            continue
        if cost >= 7:
            bins["7+"] += 1
        else:
            bins[str(cost)] += 1
    return bins


def summarize_drafted_deck(
    card_ids: list[str] | tuple[str, ...],
    catalog: Optional[CardCatalog] = None,
) -> list[dict[str, Any]]:
    """Group drafted `card_ids` into cost-sorted display rows (`card_id`, `name_zh`, `cost`, `count`, `rarity`)."""
    cat = catalog or default_catalog()
    raw_db = cat.raw_cards_dict() if cat is not None else {}
    counts: dict[str, int] = {}
    order: list[str] = []
    for cid in card_ids:
        if not cid:
            continue
        if cid not in counts:
            counts[cid] = 0
            order.append(cid)
        counts[cid] += 1

    rows: list[dict[str, Any]] = []
    for cid in order:
        meta = raw_db.get(cid) or {}
        cost_raw = meta.get("cost")
        try:
            cost = int(cost_raw) if cost_raw is not None else 0
        except (TypeError, ValueError):
            cost = 0
        rows.append(
            {
                "card_id": cid,
                "name_zh": str(meta.get("name") or cid),
                "cost": cost,
                "count": counts[cid],
                "rarity": str(meta.get("rarity") or "COMMON").upper(),
                "card_type": str(meta.get("type") or "").upper(),
            }
        )
    rows.sort(key=lambda r: (r["cost"], r["name_zh"], r["card_id"]))
    return rows


def decision_to_dict(decision: Optional[DraftDecision], catalog: Optional[CardCatalog] = None) -> Optional[dict[str, Any]]:
    """Serialize a `DraftDecision` into a JSON-friendly dictionary for UI telemetry."""
    if decision is None:
        return None
    cat = catalog or default_catalog()
    raw_db = cat.raw_cards_dict() if cat is not None else {}

    def _pkg_names(pkg_ids: tuple[str, ...]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for pid in pkg_ids:
            meta = raw_db.get(pid) or {}
            cost_raw = meta.get("cost")
            try:
                cost = int(cost_raw) if cost_raw is not None else None
            except (TypeError, ValueError):
                cost = None
            items.append(
                {
                    "card_id": pid,
                    "name_zh": str(meta.get("name") or pid),
                    "cost": cost,
                }
            )
        return items

    evals_out: list[dict[str, Any]] = []
    for ev in decision.evaluations:
        meta = raw_db.get(ev.card_id) or {}
        cost: Optional[int] = None
        if meta.get("cost") is not None:
            try:
                cost = int(meta["cost"])
            except (TypeError, ValueError):
                cost = None
        if decision.phase == "HERO_PICK":
            hero_cls = ev.card_id
            hero_cls_zh = class_label(hero_cls) if hero_cls else ""
        else:
            raw_cls = str(meta.get("cardClass") or "").strip().upper()
            raw_classes = meta.get("classes")
            if isinstance(raw_classes, list) and len(raw_classes) >= 2:
                norm_classes = [str(x).strip().upper() for x in raw_classes if str(x).strip()]
                hero_cls = "/".join(norm_classes)
                hero_cls_zh = " / ".join(class_label(c) for c in norm_classes)
            elif raw_cls:
                hero_cls = raw_cls
                hero_cls_zh = class_label(raw_cls)
            elif isinstance(raw_classes, list) and raw_classes:
                hero_cls = str(raw_classes[0]).strip().upper()
                hero_cls_zh = class_label(hero_cls) if hero_cls else ""
            else:
                hero_cls = ""
                hero_cls_zh = ""
        card_type = "HERO" if decision.phase == "HERO_PICK" else str(meta.get("type") or "")
        base_wr = ev.drawn_win_rate if ev.drawn_win_rate is not None else ev.deck_win_rate
        pkg_mean = (
            round(ev.package_mean_score, 1)
            if ev.package_mean_score is not None
            else None
        )
        evals_out.append(
            {
                "slot": ev.slot,
                "card_id": ev.card_id,
                "name_zh": ev.name_zh or str(meta.get("name") or ev.card_id),
                "hero_class": hero_cls,
                "hero_class_zh": hero_cls_zh,
                "card_type": card_type,
                "cost": cost,
                "rarity": str(meta.get("rarity") or ""),
                "package_cards": _pkg_names(ev.package_card_ids),
                "base_winrate": base_wr,
                "win_rate_metric": ev.win_rate_metric,
                "data_source_note": ev.data_source_note,
                "sample_games": ev.num_games,
                "base_score": round(ev.base_score, 1),
                "package_score": pkg_mean,
                "curve_delta": round(ev.curve_delta, 1),
                "synergy_delta": round(ev.synergy_delta, 1),
                "final_score": round(ev.total_score, 1),
                "class_rank": ev.class_rank,
                "fit_notes": list(ev.fit_notes),
                "source": "public_stats" if ev.from_public_stats else "offline_heuristic",
                "notes": [ev.reason] if ev.reason else [],
                "chosen": ev.slot == decision.chosen_slot,
            }
        )
    degraded = bool(decision.evaluations) and not any(e.from_public_stats for e in decision.evaluations)
    return {
        "phase": decision.phase,
        "chosen_slot": decision.chosen_slot,
        "chosen_card_id": decision.chosen_card_id,
        "chosen_name_zh": decision.chosen_name_zh,
        "reason": decision.reason,
        "degraded": degraded,
        "cut_card_ids": list(decision.cut_card_ids),
        "evaluations": evals_out,
    }


class ArenaAutomationRunner:
    """Thread-safe cross-platform Arena draft + match runner."""

    STAGE_LABELS: dict[str, str] = {
        "idle": "待机",
        "initializing": "初始化公开数据与日志",
        "launching_hs": "等待炉石客户端",
        "main_menu": "主菜单 · 进入竞技模式",
        "mode_select": "选择竞技场模式",
        "ticket_entry": "竞技场通票 / 金币入场",
        "awaiting_manual_entry": "等待手动入场",
        "hero_pick": "竞技场 · 选择英雄",
        "hero_confirm": "竞技场 · 确认英雄",
        "legendary_pick": "竞技场 · 首抓传说组合包",
        "card_pick": "竞技场 · 自动选牌中",
        "redraft_pick": "地下竞技场 · 战败补牌",
        "redraft_cut": "地下竞技场 · 编辑套牌剔牌",
        "ready_up": "竞技场 · 备战就绪",
        "matching": "竞技场 · 匹配对手中",
        "battling": "竞技场 · 对局进行中",
        "post_game": "竞技场 · 对局结算过渡",
        "rewards": "竞技场 · 领取奖励",
        "advising": "只读选牌助手运行中",
        "stopping": "正在停止",
        "stopped": "已停止",
    }

    def __init__(
        self,
        config: ArenaRunConfig,
        *,
        feed: Optional[HsReplayArenaStatsFeed] = None,
        strategy: Optional[ArenaDraftProvider] = None,
        perceiver: Optional[ArenaVisionPerceiver] = None,
        catalog: Optional[CardCatalog] = None,
        log_tracker: Optional[ArenaLogTracker] = None,
        logger: Optional[Callable[[str, str], None]] = None,
        capture_fn: Optional[Callable[[], tuple[Any, Any]]] = None,
        click_fn: Optional[Callable[[int, int], bool]] = None,
        launcher_fn: Optional[Callable[[], dict[str, Any]]] = None,
        battle_runner_fn: Optional[Callable[[], Optional[bool]]] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
    ) -> None:
        self.config = config
        self._catalog = catalog or default_catalog()
        self.feed = feed or default_arena_stats_feed()
        raw_db = self._catalog.raw_cards_dict() if self._catalog is not None else {}
        self.strategy: ArenaDraftProvider = strategy or PublicArenaDraftStrategy(
            feed=self.feed,
            cards_by_id=raw_db,
            allow_network=False,
        )
        self.perceiver = perceiver or ArenaVisionPerceiver(catalog=self._catalog)
        self.log_tracker = log_tracker or ArenaLogTracker(
            config.log_root,
            package_lookup=self._lookup_package_ids,
        )
        self._emit = logger or (lambda level, msg: None)
        self._capture_fn = capture_fn
        self._click_fn = click_fn
        self._launcher_fn = launcher_fn
        self._battle_runner_fn = battle_runner_fn
        self._raw_sleep_fn = sleep_fn

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._stop_after_game = False
        self._stage: str = "idle"
        self._stage_note: str = ""
        self._last_decision: Optional[DraftDecision] = None
        self._last_decision_ts: float = 0.0
        self._draft_overlay_until = 0.0
        self._draft_sidebar_phase: Optional[DraftPhase] = None
        self._draft_sidebar_until = 0.0
        self._startup_focus_attempted = False
        self._macos_canvas_primed = False
        self._last_logged_sig: Optional[tuple[Any, ...]] = None
        self._pending_sig: Optional[tuple[Any, ...]] = None
        self._pending_frames: int = 0
        self._optimistic_hero_class: str = ""
        self._matches_played: int = 0
        self._matches_won: int = 0
        self._picks_made: int = 0
        self._started_at: float = 0.0
        self._finished_at: float = 0.0
        self._stopped_reason: str = ""
        self._match_updates = None
        self._ocr_pool: Optional[ThreadPoolExecutor] = None

    # ---------------------------------------------------------------- Lifecycle Control
    def request_stop(self, reason: str = "user_stop") -> None:
        with self._lock:
            in_combat = self._stage == "battling" and not self.config.advising_only
            self._stop_event.set()
            self._stopped_reason = reason
            self._stage = "stopping"
            if in_combat:
                from . import fsm_action
                fsm_action.request_immediate_stop()

    def request_stop_after_game(self, enabled: bool = True) -> None:
        with self._lock:
            self._stop_after_game = bool(enabled)

    @property
    def stop_requested(self) -> bool:
        return self._stop_event.is_set()

    @property
    def stop_after_game(self) -> bool:
        with self._lock:
            return self._stop_after_game

    def _sleep(self, seconds: float) -> bool:
        """Interruptible sleep. Returns `False` if stop was requested."""
        if self._stop_event.is_set():
            return False
        dur = max(0.0, float(seconds))
        if dur <= 0.0:
            return not self._stop_event.is_set()
        if self._raw_sleep_fn is not None:
            self._raw_sleep_fn(dur)
            return not self._stop_event.is_set()
        return not self._stop_event.wait(timeout=dur)

    def _log(self, level: str, msg: str) -> None:
        try:
            self._emit(level, msg)
        except Exception:
            pass

    def _set_stage(self, stage: str, note: str = "") -> None:
        with self._lock:
            self._stage = stage
            if note:
                self._stage_note = note

    def _lookup_package_ids(self, key_card_id: str) -> tuple[str, ...]:
        try:
            snap = self.feed.snapshot(allow_network=False)
            if snap is None:
                return ()
            return snap.lookup_package_ids(key_card_id)
        except Exception:
            return ()

    def _current_pool_ids(self) -> frozenset[str]:
        try:
            snap = self.feed.snapshot(allow_network=False)
            return snap.pool_card_ids if snap is not None else frozenset()
        except Exception:
            return frozenset()

    # ---------------------------------------------------------------- Platform I/O Wrappers
    def _capture(self) -> tuple[Any, Any]:
        if self._capture_fn is not None:
            return self._capture_fn()
        from . import battle_entry

        return battle_entry.capture_client_frame()

    def _inspect(self, frame: Any, **kwargs: Any) -> ArenaScreenPerception:
        # OCR can outlive a stop request. Only the runner owns input and dispatches actions.
        from .click_driver import ActionCancelled

        if self._ocr_pool is None:
            return self.perceiver.inspect_frame(frame, **kwargs)
        pending = self._ocr_pool.submit(self.perceiver.inspect_frame, frame, **kwargs)
        while not pending.done():
            if self._stop_event.wait(0.04):
                raise ActionCancelled("stopped")
        if self.stop_requested:
            raise ActionCancelled("stopped")
        return pending.result()

    def _click(self, x: int, y: int) -> bool:
        if self.config.advising_only or self._stop_event.is_set():
            return False
        if self._click_fn is not None:
            return bool(self._click_fn(int(x), int(y)))
        import sys
        from . import battle_entry

        if sys.platform == "darwin" and not self._macos_canvas_primed:
            # Unity on macOS frequently swallows the very first left-click after window
            # activation (because `_ensure_hearthstone_window` already set AXFrontmost=True,
            # causing `_ensure_macos_canvas_focused` to skip its primer). Send one harmless
            # right-click on neutral side wood before our first authorized left-click.
            try:
                from . import click_driver as _cd

                _hwnd = battle_entry.hearthstone_hwnd()
                if _hwnd:
                    _m = _cd._display_mapping()
                    _ax, _ay = _cd._to_screen(1700, 500, _m)
                    if _cd.point_targets_hearthstone(_ax, _ay, _hwnd):
                        _mouse = _cd._default_mouse_controller()
                        _cd._send_physical_click(_mouse, _ax, _ay, _cd.Button.right, humanized=False, mapping=_m)
                        _cd.rand_sleep(0.12)
                        self._macos_canvas_primed = True
            except Exception:
                pass
        return bool(battle_entry.click_at(int(x), int(y)))

    def _ensure_hearthstone_window(self) -> bool:
        """Ensure Hearthstone is running (launching via Battle.net if needed in auto mode)."""
        if self._capture_fn is not None:
            frame, _ = self._capture()
            return frame is not None
        from . import battle_entry

        if battle_entry.hearthstone_hwnd() != 0:
            if not self.config.advising_only and not self._startup_focus_attempted and not self.stop_requested:
                from ..viewport.get_screen import focus_hearthstone_if_present

                self._startup_focus_attempted = True
                focus_hearthstone_if_present()
            return True
        if self.config.advising_only:
            return False
        self._set_stage("launching_hs", "未检测到炉石窗口，正在通过战网拉起客户端…")
        self._log("SYS", "[竞技场] 未检测到《炉石传说》窗口，正在自动拉起客户端…")
        launcher = self._launcher_fn or (lambda: battle_entry.default_launcher(logger=lambda m: self._log("INFO", m)))
        res = launcher()
        if not res.get("ok"):
            self._log("WARN", f"[竞技场] 自动拉起炉石未就绪：{res.get('error') or '请手动启动炉石传说'}")
            return False
        # The shared launcher already focuses the new game window.
        self._startup_focus_attempted = True
        return True

    # ---------------------------------------------------------------- Snapshot for UI
    def _clear_draft_overlay(self, *, keep_sidebar: bool = False) -> None:
        with self._lock:
            self._draft_overlay_until = 0.0
            if not keep_sidebar:
                self._draft_sidebar_until = 0.0

    def _note_draft_phase(self, phase: DraftPhase) -> None:
        with self._lock:
            self._draft_sidebar_phase = phase
            self._draft_sidebar_until = time.monotonic() + DRAFT_OVERLAY_TTL

    def snapshot(self) -> dict[str, Any]:
        log_snap = self.log_tracker.snapshot()
        with self._lock:
            stage = self._stage
            note = self._stage_note
            decision = self._last_decision
            decision_ts = self._last_decision_ts
            overlay_allowed = stage != "stopped" and not self.stop_requested
            now = time.monotonic()
            draft_visible = overlay_allowed and now < self._draft_overlay_until
            sidebar_phase = (
                self._draft_sidebar_phase if overlay_allowed and now < self._draft_sidebar_until else None
            )
            hero_cls = log_snap["hero_class"] or self._optimistic_hero_class
            drafted_cards = list(log_snap["drafted_cards"])
            matches_played = self._matches_played
            matches_won = self._matches_won
            picks_made = self._picks_made
            started_at = self._started_at
            stop_after = self._stop_after_game
            stopped_reason = self._stopped_reason

        curve = compute_mana_curve(drafted_cards, self._catalog)
        deck_rows = summarize_drafted_deck(drafted_cards, self._catalog)
        return {
            "stage": stage,
            "stage_label": self.STAGE_LABELS.get(stage, stage),
            "stage_note": note,
            "arena_mode": self.config.arena_mode,
            "draft_source": self.config.draft_source,
            "advising_only": self.config.advising_only,
            "auto_battle": self.config.auto_battle,
            "auto_new_ticket": self.config.auto_new_ticket,
            "auto_buy_ticket_gold": self.config.auto_buy_ticket_gold,
            "combat_strategy": self.config.combat_strategy,
            "stop_after_game": stop_after,
            "stopped_reason": stopped_reason,
            "hero_class": hero_cls,
            "hero_class_zh": class_label(hero_cls) if hero_cls else "",
            "draft_mode_log": log_snap["draft_mode"],
            "drafted_count": len(drafted_cards),
            "drafted_cards": drafted_cards,
            "deck_rows": deck_rows,
            "mana_curve": curve,
            "arena_wins": log_snap["wins"],
            "arena_losses": log_snap["losses"],
            "matches_played": matches_played,
            "matches_won": matches_won,
            "picks_made": picks_made,
            "started_at": started_at or None,
            "last_decision": decision_to_dict(decision, self._catalog),
            "last_decision_ts": decision_ts or None,
            "draft_visible": draft_visible,
            "draft_sidebar_phase": sidebar_phase,
        }

    # ---------------------------------------------------------------- In-Match Combat Handoff
    def _start_match(self, point: tuple[int, int]) -> bool:
        """Require our own successful queue action and a fresh Arena game in the same session."""
        if self._battle_runner_fn is None:
            session = find_latest_session_dir(self.config.log_root)
            if session is None:
                self._log("WARN", "[竞技场] 未找到当前日志会话，暂停匹配。")
                return False
            path = session / "Power.log"
            offset = path.stat().st_size if path.exists() else 0
        if not self._click(*point):
            return False
        self._set_stage("matching", "已点击开始，等待匹配进入对局…")
        if self._battle_runner_fn is not None:
            return True
        updates = arena_power_updates(self.config.log_root, path, offset)
        for _ in range(56):
            if self.stop_requested:
                return False
            try:
                first = next(updates)
            except (OSError, RuntimeError) as exc:
                self._log("WARN", f"[竞技场] {exc}")
                return False
            if first is not None:
                self._match_updates = chain((first,), updates)
                return True
            if not self._sleep(0.8):
                return False
        self._log("WARN", "[竞技场] 未能确认新竞技场对局，停止操作，请手动检查。")
        return False

    def _run_active_arena_match(self) -> Optional[bool]:
        """Execute one confirmed Arena match. Only COMPLETE may advance settlement."""
        if self.stop_requested or not self.config.auto_battle or self.config.advising_only:
            return None
        if self._battle_runner_fn is not None:
            self._set_stage("battling", f"正在使用策略 {self.config.combat_strategy} 进行竞技场对战")
            won = self._battle_runner_fn()
            with self._lock:
                self._matches_played += 1
                if won:
                    self._matches_won += 1
            return won

        from . import click_driver
        from . import fsm_action as fsm

        from ..perception import log_op, log_state as ls_mod
        from .constants import constants as cc

        prev_quitting = fsm.quitting_flag
        prev_after = fsm.stop_after_current_game
        prev_shutdown = fsm.shutdown_event.is_set()
        prev_override = fsm.runtime_strategy_override
        prev_state, prev_time = fsm.FSM_state, fsm.time_begin
        prev_reader, prev_log = fsm.log_iter, fsm.log_state
        prev_generation = fsm.active_game_generation
        prev_cache = fsm._snapshot_cache_key, fsm._snapshot_cache
        prev_cc_root = getattr(cc, "HEARTHSTONE_LOG_ROOT", "")
        prev_log_op_root = getattr(log_op, "HEARTHSTONE_LOG_ROOT", "")
        prev_ls_root = getattr(ls_mod, "HEARTHSTONE_LOG_ROOT", "")
        prev_fsm_root = getattr(fsm, "HEARTHSTONE_LOG_ROOT", "")
        prev_cc_name = getattr(cc, "YOUR_NAME", "")
        prev_ls_name = getattr(ls_mod, "MY_NAME", "")
        won_match = None
        completed = False
        try:
            if self.config.log_root:
                cc.HEARTHSTONE_LOG_ROOT = self.config.log_root
                log_op.HEARTHSTONE_LOG_ROOT = self.config.log_root
                ls_mod.HEARTHSTONE_LOG_ROOT = self.config.log_root
                fsm.HEARTHSTONE_LOG_ROOT = self.config.log_root
            if self.config.player_name:
                cc.YOUR_NAME = self.config.player_name
                ls_mod.MY_NAME = self.config.player_name
            fsm.quitting_flag = False
            fsm.stop_after_current_game = False
            fsm.set_runtime_strategy_override(self.config.combat_strategy)
            self._set_stage("battling", f"竞技场对局接管中（出牌策略：{self.config.combat_strategy}）")
            if self.stop_requested:
                return None
            # init() closes its previous iterator. Leave the ladder reader untouched.
            fsm.log_iter = None
            fsm.init()
            if self.config.player_name and getattr(fsm, "log_state", None) is not None:
                fsm.log_state.MY_NAME = self.config.player_name
            if self._match_updates is not None:
                fsm.log_iter = self._match_updates
            while not self.stop_requested and not fsm.quitting_flag:
                if not fsm.update_log_state():
                    break
                ls = fsm.log_state
                if not ls.game_entity_id:
                    break
                if ls.is_end:
                    completed = True
                    break
                if self.stop_requested or fsm.shutdown_event.is_set():
                    break
                if ls.game_num_turns_in_play <= 0:
                    fsm.FSM_state = fsm.FSM_CHOOSING_CARD
                    nxt = fsm.ChoosingCardAction()
                else:
                    fsm.FSM_state = fsm.FSM_BATTLING
                    nxt = fsm.Battling()
                if not fsm.log_state.game_entity_id:
                    break
                if fsm.log_state.is_end:
                    completed = True
                    break
                if nxt in (fsm.FSM_QUITTING_BATTLE, fsm.FSM_ERROR):
                    break
            if completed and not self.stop_requested:
                try:
                    won_match = fsm.log_state.my_entity.query_tag("PLAYSTATE") == "WON"
                except (KeyError, AttributeError):
                    pass
        except (SystemExit, fsm.ActionCancelled):
            completed = False
        finally:
            with self._lock:
                if self._stage == "battling":
                    self._stage = "post_game"
            click_driver.set_in_battle(False)
            fsm.set_runtime_strategy_override(prev_override)
            cc.HEARTHSTONE_LOG_ROOT = prev_cc_root
            log_op.HEARTHSTONE_LOG_ROOT = prev_log_op_root
            ls_mod.HEARTHSTONE_LOG_ROOT = prev_ls_root
            fsm.HEARTHSTONE_LOG_ROOT = prev_fsm_root
            cc.YOUR_NAME = prev_cc_name
            ls_mod.MY_NAME = prev_ls_name
            fsm.FSM_state, fsm.time_begin = prev_state, prev_time
            fsm.log_iter, fsm.log_state = prev_reader, prev_log
            fsm.active_game_generation = prev_generation
            fsm._snapshot_cache_key, fsm._snapshot_cache = prev_cache
            fsm.stop_after_current_game = prev_after
            fsm.quitting_flag = prev_quitting
            if prev_shutdown:
                fsm.shutdown_event.set()
            else:
                fsm.shutdown_event.clear()
            self._match_updates = None

        if self.stop_requested:
            return None
        if not completed:
            self._log("WARN", "[竞技场] 对局中断，未确认结算，已停止操作。")
            self.request_stop("match_interrupted")
            return None

        with self._lock:
            self._matches_played += 1
            if won_match:
                self._matches_won += 1

        self._dismiss_post_game_to_arena()
        return won_match

    def _dismiss_post_game_to_arena(self) -> None:
        """Click through victory/defeat banners until any Arena screen (Ready-Up / Redraft / Rewards) appears."""
        if self._stop_event.is_set() or self.config.advising_only:
            return
        self._set_stage("post_game", "对局结束，正在推进结算画面返回竞技场面板…")
        if not self._sleep(3.2):
            return
        pool_ids = self._current_pool_ids()
        for _ in range(10):
            if self._stop_event.is_set():
                return
            self.log_tracker.sync()
            frame, _ = self._capture()
            if frame is not None:
                snap = self.log_tracker.snapshot()
                perc = self._inspect(
                    frame,
                    target_mode=self.config.arena_mode,
                    hero_class=snap["hero_class"] or self._optimistic_hero_class,
                    drafted_count=snap["drafted_count"],
                    draft_mode_log=snap["draft_mode"],
                    pool_ids=pool_ids,
                    package_lookup=self._lookup_package_ids,
                )
                if perc.screen in (
                    "ready_up",
                    "card_pick",
                    "legendary_pick",
                    "redraft_cut",
                    "rewards",
                    "mode_select",
                    "main_menu",
                ):
                    return
                if perc.screen != "ticket_entry":
                    ticket_blocked_streak = 0
                    ticket_click_fail_streak = 0

                if perc.screen == "ticket_entry":
                    return
                if any(text.strip() in ("胜利", "失败", "平局", "点击继续") for text in perc.raw_lines):
                    self._click(960, 650)
            if not self._sleep(1.2):
                return

    # ---------------------------------------------------------------- Draft Step Handlers
    def _evaluate_candidates(
        self,
        phase: DraftPhase,
        candidates: tuple[DraftCandidate, ...],
        log_snap: dict[str, Any],
        *,
        redraft_cuts_remaining: Optional[int] = None,
    ) -> DraftDecision:
        hero_cls = log_snap["hero_class"] or self._optimistic_hero_class
        drafted = tuple(log_snap["drafted_cards"])
        pick_index = 0 if phase == "HERO_PICK" else (len(drafted) + 1)
        obs = DraftObservation(
            arena_mode=self.config.arena_mode,
            phase=phase,
            hero_class=hero_cls,
            pick_index=pick_index,
            drafted_card_ids=drafted,
            candidates=candidates,
            wins=int(log_snap["wins"]),
            losses=int(log_snap["losses"]),
            redraft_cuts_remaining=redraft_cuts_remaining,
        )
        decision = self.strategy.decide_draft(obs)
        sig = (phase, tuple(c.card_id for c in candidates))
        with self._lock:
            self._last_decision = decision
            self._last_decision_ts = time.time()
            self._draft_overlay_until = (
                time.monotonic() + DRAFT_OVERLAY_TTL if phase in DRAFT_OVERLAY_PHASES else 0.0
            )
            already_logged = self._last_logged_sig == sig
            self._last_logged_sig = sig

        if not already_logged:
            parts = []
            for ev in decision.evaluations:
                star = "★" if ev.slot == decision.chosen_slot else " "
                parts.append(f"{star}[{ev.slot + 1}]{ev.name_zh}({ev.total_score:.1f})")
            prefix = "[竞技场建议]" if self.config.advising_only else "[策略推荐][竞技场]"
            self._log(
                "INFO",
                f"{prefix} {phase} 第 {pick_index} 抓：{' | '.join(parts)} → 推荐「{decision.chosen_name_zh}」（{decision.reason}）",
            )
        return decision

    def _confirm_candidate_stability(self, sig: tuple[Any, ...]) -> bool:
        needed = max(1, int(self.config.stability_frames))
        if self.config.advising_only or needed <= 1:
            return True
        with self._lock:
            if self._pending_sig == sig:
                self._pending_frames += 1
            else:
                self._pending_sig = sig
                self._pending_frames = 1
            return self._pending_frames >= needed

    def _reset_stability(self) -> None:
        with self._lock:
            self._pending_sig = None
            self._pending_frames = 0

    def _wait_for_pick_advance(
        self,
        *,
        prev_pick_seq: int,
        prev_sig: tuple[Any, ...],
        chosen_cand: DraftCandidate,
        is_hero: bool,
    ) -> None:
        """Wait for `Arena.log` `pick_seq` to advance; only commit optimistic pick if screen candidates actually changed."""
        for _ in range(8):
            if not self._sleep(0.28):
                return
            self.log_tracker.sync()
            cur = self.log_tracker.snapshot()
            if cur["pick_seq"] > prev_pick_seq:
                self._clear_draft_overlay(keep_sidebar=True)
                return

        if self.stop_requested:
            return
        frame, _ = self._capture()
        if frame is None:
            self._clear_draft_overlay(keep_sidebar=True)
            return
        snap = self.log_tracker.snapshot()
        if snap["pick_seq"] > prev_pick_seq:
            self._clear_draft_overlay()
            return
        verify_perc = self._inspect(
            frame,
            target_mode=self.config.arena_mode,
            hero_class=snap["hero_class"] or self._optimistic_hero_class,
            drafted_count=snap["drafted_count"],
            draft_mode_log=snap["draft_mode"],
            pool_ids=self._current_pool_ids(),
            package_lookup=self._lookup_package_ids,
        )
        new_sig = (verify_perc.draft_phase, tuple(c.card_id for c in verify_perc.candidates))
        if new_sig == prev_sig:
            # Same 3 candidates still on screen -> click was swallowed or animation stalled; do NOT inflate card count!
            return
        self._clear_draft_overlay(keep_sidebar=True)

        if is_hero:
            with self._lock:
                self._optimistic_hero_class = chosen_cand.hero_class or chosen_cand.card_id
        else:
            self.log_tracker.record_optimistic_pick(
                chosen_cand.card_id,
                hero_class=self._optimistic_hero_class,
                package_card_ids=chosen_cand.package_card_ids,
            )

    # ---------------------------------------------------------------- Main Loop
    def run(self) -> dict[str, Any]:
        """Run the Arena automation / read-only draft helper loop until stopped or completed."""
        from . import click_driver

        if self.stop_requested:
            return self.snapshot()
        self._ocr_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="arena-vision")
        try:
            with click_driver.action_cancellation(self._stop_event):
                return self._run_loop()
        except click_driver.ActionCancelled:
            if not self.stop_requested:
                raise
            return self.snapshot()
        finally:
            self._ocr_pool.shutdown(wait=False, cancel_futures=True)
            self._ocr_pool = None

    def _run_loop(self) -> dict[str, Any]:
        with self._lock:
            self._started_at = time.time()
            self._finished_at = 0.0
            self._stage = "initializing"

        mode_zh = "地下竞技场" if self.config.arena_mode == "underground" else "普通竞技场"
        source_zh = "网易炉石盒子 DOM" if self.config.draft_source == "hsbox" else "HSReplay 公开数据"
        action_zh = (
            "只读选牌助手"
            if self.config.advising_only
            else ("自动选牌与挂机" if self.config.auto_battle else "自动选牌")
        )
        self._log(
            "SYS",
            f"[竞技场] 启动{action_zh}（模式：{mode_zh}，选牌源：{source_zh}，"
            f"选完开打：{'是' if self.config.auto_battle else '否（仅选完30张）'}"
            + (f"，战斗策略：{self.config.combat_strategy}" if self.config.auto_battle else "")
            + "）",
        )

        # 1. Ensure `[Arena]` is configured in Hearthstone's log.config (macOS & Windows)
        try:
            log_cfg_res = ensure_arena_log_config()
            if log_cfg_res.get("arena_log_config_changed"):
                self._log(
                    "SYS",
                    "[竞技场] 已自动在 log.config 启用 [Arena] 日志通道（若炉石当前已运行，本轮将以纯视觉兜底追踪，下次重启炉石后双通道生效）。",
                )
        except Exception as exc:
            self._log("WARN", f"[竞技场] 检查 log.config [Arena] 失败（继续使用纯视觉模式）：{exc}")

        if not self.config.advising_only and has_unfinished_power_game(self.config.log_root):
            self._log("WARN", "[竞技场] 检测到未结束的对局，已停止操作，请手动完成后重新启动。")
            self.request_stop("unowned_game")
            self._set_stage("stopped")
            return self.snapshot()

        # 2. Warm up OCR & fetch public HSReplay Arena card stats snapshot
        self.perceiver.warmup_async()
        snap = self.feed.snapshot(allow_network=False)
        if snap is None or not snap.pool_card_ids:
            self._log(
                "WARN",
                f"[竞技场] 公开胜率接口暂不可达（{self.feed.last_error or '离线'}），已自动降级为本地 cards.json 身材关键词启发式选牌。",
            )
        else:
            self._log(
                "SYS",
                f"[竞技场] 公开竞技场胜率库已就绪：{len(snap.pool_card_ids)} 张当期卡牌、{len(snap.legendary_packages)} 组传说组合包（{snap.source}）。",
            )

        hero_pending = False
        run_entered = False
        awaiting_manual_entry = False
        pending_nav_action = ""
        ticket_flow_state = ""
        get_more_clicked = False
        entry_ticket_clicked = False
        confirm_ticket_clicked = False
        toast_dismiss_clicked = False
        shop_closed_after_purchase = False
        gold_buy_commits = 0
        ticket_step_clicks = 0
        ticket_blocked_streak = 0
        ticket_click_fail_streak = 0
        max_gold_buys = 2 if self.config.arena_mode == "underground" else 1
        redraft_cuts_done = 0
        redraft_stall_streak = 0
        last_redraft_sig: Optional[tuple[str, ...]] = None
        try:
            while not self._stop_event.is_set():
                self.log_tracker.sync()

                if not self._ensure_hearthstone_window():
                    self._clear_draft_overlay()
                    self._reset_stability()
                    if not self._sleep(1.5):
                        break
                    continue

                frame, _mapping = self._capture()
                if frame is None:
                    self._clear_draft_overlay()
                    self._reset_stability()
                    if not self._sleep(1.0):
                        break
                    continue

                log_snap = self.log_tracker.snapshot()
                eff_hero_class = log_snap["hero_class"] or self._optimistic_hero_class
                perc: ArenaScreenPerception = self._inspect(
                    frame,
                    target_mode=self.config.arena_mode,
                    hero_class=eff_hero_class,
                    drafted_count=log_snap["drafted_count"],
                    draft_mode_log=log_snap["draft_mode"],
                    pool_ids=self._current_pool_ids(),
                    package_lookup=self._lookup_package_ids,
                    ticket_flow_state=ticket_flow_state,
                )

                if perc.extra and perc.extra.get("detected_hero_class") and not eff_hero_class:
                    with self._lock:
                        self._optimistic_hero_class = str(perc.extra["detected_hero_class"])
                    eff_hero_class = self._optimistic_hero_class

                # Confirm previous navigation click once the screen/log visibly advances.
                if pending_nav_action == "splash_start" and perc.screen != "loading":
                    self._log("INFO", "[操作确认][竞技场] 已通过启动画面")
                    pending_nav_action = ""
                elif pending_nav_action == "main_menu" and (
                    perc.screen not in ("main_menu", "loading", "unknown")
                    or (perc.screen == "unknown" and log_snap["draft_mode"] == "NO_ACTIVE_DRAFT")
                ):
                    self._log("INFO", "[操作确认][竞技场] 已进入竞技场界面")
                    pending_nav_action = ""
                elif pending_nav_action == "mode_select" and perc.screen not in ("mode_select", "unknown"):
                    self._log("INFO", f"[操作确认][竞技场] 已切换到「{mode_zh}」")
                    pending_nav_action = ""

                if (
                    not awaiting_manual_entry
                    and (
                        perc.screen == "ticket_entry"
                        or (
                            perc.screen == "unknown"
                            and log_snap["draft_mode"] == "NO_ACTIVE_DRAFT"
                            and not run_entered
                            and self._stage in ("main_menu", "mode_select")
                        )
                    )
                    and (
                        self.config.advising_only
                        or (not self.config.auto_new_ticket and not self.config.auto_buy_ticket_gold)
                    )
                ):
                    awaiting_manual_entry = True
                    self._clear_draft_overlay()
                    self._reset_stability()
                    self._set_stage("awaiting_manual_entry", "已进入竞技场，请在炉石手动入场，出现选牌后会自动继续。")
                    self._log("SYS", "[竞技场] 等待手动入场。确认进入选牌画面后自动继续，Ctrl+Q 可停止等待。")

                if awaiting_manual_entry:
                    if perc.draft_phase not in DRAFT_OVERLAY_PHASES or not perc.candidates:
                        self._reset_stability()
                        if not self._sleep(max(1.0, self.config.poll_interval_sec)):
                            break
                        continue

                    sig = (perc.draft_phase, tuple(c.card_id for c in perc.candidates))
                    if not self._confirm_candidate_stability(sig):
                        if not self._sleep(0.32):
                            break
                        continue
                    if not self.config.advising_only and has_unfinished_power_game(self.config.log_root):
                        self._log("WARN", "[竞技场] 检测到已有对局，已停止等待手动入场。")
                        self.request_stop("unowned_game")
                        break
                    awaiting_manual_entry = False
                    self._log("SYS", "[竞技场] 已进入选牌画面，继续选牌。")

                if perc.draft_phase in DRAFT_OVERLAY_PHASES or perc.draft_phase == "REDRAFT_CUT":
                    self._note_draft_phase(perc.draft_phase)
                    if not perc.candidates:
                        self._clear_draft_overlay(keep_sidebar=True)
                else:
                    self._clear_draft_overlay(keep_sidebar=perc.screen == "unknown")

                if self.config.advising_only:
                    self._set_stage("advising", perc.note or "等待竞技场选英雄 / 选牌画面…")
                    if perc.screen in ("hero_pick", "legendary_pick", "card_pick", "redraft_cut") and perc.candidates:
                        phase = perc.draft_phase or "CARD_PICK"
                        self._evaluate_candidates(phase, perc.candidates, log_snap)
                    if not self._sleep(self.config.poll_interval_sec):
                        break
                    continue

                # A hero/legendary-package confirmation is valid only immediately after our own click.
                if perc.screen not in ("hero_confirm", "unknown"):
                    hero_pending = False
                if perc.screen in ("hero_pick", "hero_confirm", "legendary_pick", "card_pick", "redraft_cut", "ready_up"):
                    run_entered = True
                if (perc.screen == "unknown" and self._capture_fn is None
                        and any("重新连接" in t for t in perc.raw_lines)):
                    from . import battle_entry

                    reconnect = battle_entry.detect_offline_reconnect_point(frame)
                    if reconnect is not None:
                        self._click(*reconnect)
                        self._sleep(3.0)
                        continue

                # ---------------- Active Automation Dispatch ----------------
                if perc.screen == "loading":
                    self._reset_stability()
                    self._set_stage("launching_hs", perc.note or "炉石正在启动加载，等待进入主界面…")
                    if perc.action_point is not None:
                        pt = perc.action_point
                        if self._click_fn is None:
                            try:
                                from ..viewport.get_screen import focus_hearthstone_if_present
                                focus_hearthstone_if_present()
                            except Exception:
                                pass
                        self._log("INFO", f"[执行][竞技场] 启动画面点击「点击开始」({pt[0]}, {pt[1]})")
                        if self._click(pt[0], pt[1]):
                            pending_nav_action = "splash_start"
                        if not self._sleep(2.2):
                            break
                        continue
                    if not self._sleep(max(1.0, self.config.poll_interval_sec)):
                        break
                    continue

                if perc.screen == "main_menu":
                    self._reset_stability()
                    self._set_stage("main_menu", perc.note)
                    pt = perc.action_point or (960, 482)
                    self._log("INFO", f"[执行][竞技场] 主菜单点击「竞技模式」({pt[0]}, {pt[1]})")
                    if self._click(pt[0], pt[1]):
                        pending_nav_action = "main_menu"
                    if not self._sleep(1.8):
                        break
                    continue

                if perc.screen == "mode_select":
                    self._reset_stability()
                    self._set_stage("mode_select", perc.note)
                    pt = perc.action_point or (1180, 520)
                    self._log("INFO", f"[执行][竞技场] 选择「{mode_zh}」({pt[0]}, {pt[1]})")
                    if self._click(pt[0], pt[1]):
                        ticket_flow_state = "mode_selected"
                        pending_nav_action = "mode_select"
                    if not self._sleep(1.6):
                        break
                    continue

                if perc.screen != "ticket_entry":
                    ticket_blocked_streak = 0
                    ticket_click_fail_streak = 0

                if perc.screen == "ticket_entry":
                    self._reset_stability()
                    self._set_stage("ticket_entry", perc.note)
                    ticket_act = str((perc.extra or {}).get("ticket_action") or "blocked")
                    gold_cost = (perc.extra or {}).get("gold_cost")

                    def _pause_for_manual_entry(note: str, warn_log: str) -> bool:
                        nonlocal awaiting_manual_entry
                        awaiting_manual_entry = True
                        self._clear_draft_overlay()
                        self._reset_stability()
                        self._set_stage("awaiting_manual_entry", note)
                        self._log("WARN", warn_log)
                        return self._sleep(max(1.0, self.config.poll_interval_sec))

                    if ticket_act == "insufficient_gold":
                        if not _pause_for_manual_entry(
                            "账号金币不足，请手动处理入场（绝不点符文石），进选牌后自动继续。",
                            "[竞技场] 检测到账号金币不足，无法使用金币购买旅店通票（绝不使用符文石），已转为等待手动入场。",
                        ):
                            break
                        continue

                    if ticket_act in ("open_gold_shop", "zero_tickets", "buy_gold_select", "buy_gold_confirm") and not self.config.auto_buy_ticket_gold:
                        if ticket_act in ("open_gold_shop", "zero_tickets"):
                            note_msg = "当前 0 张通票，请手动购票入场（或开启金币购票），进选牌后自动继续。"
                            warn_msg = "[竞技场] 当前账号 0 张旅店通票，且未开启「自动使用金币购买旅店通票」，已转为等待手动入场。"
                        else:
                            note_msg = "未开启自动金币购票，请手动完成购票入场，进选牌后自动继续。"
                            warn_msg = "[竞技场] 检测到金币购票弹窗，但未开启「自动使用金币购买旅店通票」，已转为等待手动入场。"
                        if not _pause_for_manual_entry(note_msg, warn_msg):
                            break
                        continue

                    if ticket_act in ("enter_ticket", "confirm_ticket") and not self.config.auto_new_ticket:
                        if not _pause_for_manual_entry(
                            "未开启自动使用通票，请手动点击入场，进选牌后自动继续。",
                            "[竞技场] 检测到旅店通票入场按钮，但未开启「自动使用旅店通票入场」，已转为等待手动入场。",
                        ):
                            break
                        continue

                    if (
                        not run_entered
                        and ticket_step_clicks < 6
                        and not perc.action_point
                        and ticket_act == "blocked"
                        and ticket_blocked_streak < 3
                    ):
                        ticket_blocked_streak += 1
                        self._set_stage("ticket_entry", "等待竞技场入场界面稳定…")
                        if not self._sleep(0.75):
                            break
                        continue

                    if run_entered or ticket_step_clicks >= 6 or not perc.action_point:
                        raw_preview = " / ".join(t.strip() for t in perc.raw_lines[:16] if t.strip())
                        preview_note = f"（状态：{ticket_act}，画面文本：{raw_preview}）" if raw_preview else f"（状态：{ticket_act}）"
                        if not _pause_for_manual_entry(
                            "未确认安全购票按钮，请手动完成入场，进选牌后自动继续。",
                            f"[竞技场] 未能确认安全的旅店通票或金币购票按钮{preview_note}，为防误触符文石或重复扣费已转为等待手动入场。",
                        ):
                            break
                        continue

                    ticket_blocked_streak = 0
                    pt = perc.action_point

                    def _click_ticket_or_retry(target_pt: tuple[int, int]) -> str:
                        """Return 'ok', 'retry', or 'stop' (after pausing or cancellation)."""
                        nonlocal ticket_click_fail_streak
                        if self._click(target_pt[0], target_pt[1]):
                            ticket_click_fail_streak = 0
                            return "ok"
                        if self.stop_requested:
                            return "stop"
                        ticket_click_fail_streak += 1
                        diag = ""
                        if self._click_fn is None:
                            try:
                                import sys as _sys
                                from ..viewport.get_screen import get_HS_hwnd
                                from ..viewport.display_mapping import display_mapping as _dm
                                from . import click_driver as _cd

                                _hwnd = get_HS_hwnd()
                                _m = _dm(_hwnd) if _hwnd else None
                                _sx, _sy = _cd._to_screen(target_pt[0], target_pt[1], _m) if _m else target_pt
                                _fm = _cd.is_allowed_hearthstone_foreground(_hwnd) if _hwnd else False
                                _pt_ok = _cd.point_targets_hearthstone(_sx, _sy, _hwnd) if _hwnd else False
                                _top = ""
                                if _sys.platform == "darwin":
                                    import Quartz  # type: ignore[import-not-found]

                                    for _info in (
                                        Quartz.CGWindowListCopyWindowInfo(
                                            Quartz.kCGWindowListOptionOnScreenOnly
                                            | Quartz.kCGWindowListExcludeDesktopElements,
                                            Quartz.kCGNullWindowID,
                                        )
                                        or []
                                    ):
                                        if (
                                            int(_info.get("kCGWindowLayer", 0)) != 0
                                            or float(_info.get("kCGWindowAlpha", 1.0)) <= 0.01
                                        ):
                                            continue
                                        _b = _info.get("kCGWindowBounds") or {}
                                        _x, _y = float(_b.get("X", 0)), float(_b.get("Y", 0))
                                        _bw, _bh = float(_b.get("Width", 0)), float(_b.get("Height", 0))
                                        if _bw >= 20 and _bh >= 20 and _x <= _sx <= _x + _bw and _y <= _sy <= _y + _bh:
                                            _top = f"{_info.get('kCGWindowOwnerName')}[id={_info.get('kCGWindowNumber')},pid={_info.get('kCGWindowOwnerPID')}]"
                                            break
                                diag = f"（hwnd={_hwnd}, screen=({_sx},{_sy}), fg={_fm}, hit={_pt_ok}, top={_top or 'none'}）"
                            except Exception as _exc:
                                diag = f"（diag_err={_exc}）"
                        if self._click_fn is None and ticket_click_fail_streak < 3:
                            self._log(
                                "WARN",
                                f"[竞技场] 点击未命中炉石前台窗口（第 {ticket_click_fail_streak}/3 次）{diag}，正在重新聚焦炉石后重试…",
                            )
                            try:
                                from ..viewport.get_screen import focus_hearthstone_if_present

                                focus_hearthstone_if_present()
                            except Exception:
                                pass
                            return "retry" if self._sleep(0.85) else "stop"
                        if not _pause_for_manual_entry(
                            "无法将鼠标落到炉石前台窗口，请切到炉石手动入场，进选牌后自动继续。",
                            "[竞技场] 连续多次未能将点击送达炉石前台窗口（可能被其他窗口遮挡或处于跨桌面切换中），已转为等待手动入场。",
                        ):
                            return "stop"
                        return "retry"

                    if ticket_act == "open_gold_shop":
                        if get_more_clicked:
                            if not _pause_for_manual_entry(
                                "点击「获取更多」后未弹出金币购票，请手动入场，进选牌后自动继续。",
                                "[竞技场] 点击「获取更多」后未弹出金币购票界面，已转为等待手动入场。",
                            ):
                                break
                            continue
                        self._log("INFO", f"[执行][竞技场] 0张通票，点击「获取更多」打开金币购票弹窗 ({pt[0]}, {pt[1]})")
                        res_click = _click_ticket_or_retry(pt)
                        if res_click == "stop":
                            break
                        if res_click == "retry":
                            continue
                        get_more_clicked = True
                        ticket_flow_state = "get_more_clicked"
                    elif ticket_act == "select_mode":
                        if ticket_flow_state != "":
                            if not _pause_for_manual_entry(
                                "请手动确认竞技场模式并入场，进选牌后自动继续。",
                                "[竞技场] 切换竞技场模式后界面未推进，已转为等待手动入场。",
                            ):
                                break
                            continue
                        self._log("INFO", f"[执行][竞技场] 入场前切换至「{mode_zh}」({pt[0]}, {pt[1]})")
                        res_click = _click_ticket_or_retry(pt)
                        if res_click == "stop":
                            break
                        if res_click == "retry":
                            continue
                        ticket_flow_state = "mode_selected"
                    elif ticket_act == "enter_ticket":
                        if entry_ticket_clicked:
                            if not _pause_for_manual_entry(
                                "点击入场后未推进，请手动确认入场，进选牌后自动继续。",
                                "[竞技场] 点击通票入场后画面未推进，为防重复点击已转为等待手动入场。",
                            ):
                                break
                            continue
                        self._log("INFO", f"[执行][竞技场] 自动点击入场 / 使用旅店通票 ({pt[0]}, {pt[1]})")
                        res_click = _click_ticket_or_retry(pt)
                        if res_click == "stop":
                            break
                        if res_click == "retry":
                            continue
                        entry_ticket_clicked = True
                        ticket_flow_state = "entry_clicked"
                    elif ticket_act == "confirm_ticket":
                        if confirm_ticket_clicked:
                            if not _pause_for_manual_entry(
                                "请手动确认通票入场，进选牌后自动继续。",
                                "[竞技场] 确认通票入场后画面未推进，已转为等待手动入场。",
                            ):
                                break
                            continue
                        self._log("INFO", f"[执行][竞技场] 确认消耗旅店通票入场 ({pt[0]}, {pt[1]})")
                        res_click = _click_ticket_or_retry(pt)
                        if res_click == "stop":
                            break
                        if res_click == "retry":
                            continue
                        confirm_ticket_clicked = True
                    elif ticket_act == "buy_gold_select":
                        if ticket_flow_state == "gold_selected":
                            if not _pause_for_manual_entry(
                                "金币购票未推进（可能金币不足），请手动入场，进选牌后自动继续。",
                                "[竞技场] 点击金币购买旅店通票后弹窗未推进（可能账号金币不足），已转为等待手动入场。",
                            ):
                                break
                            continue
                        if gold_buy_commits >= max_gold_buys:
                            if not _pause_for_manual_entry(
                                "本轮金币购票次数已达上限，请手动入场，进选牌后自动继续。",
                                "[竞技场] 本轮金币购票次数已达上限，已转为等待手动入场。",
                            ):
                                break
                            continue
                        self._log(
                            "INFO",
                            f"[执行][竞技场] 自动使用 {gold_cost or 150} 金币购买旅店通票 ({pt[0]}, {pt[1]})",
                        )
                        res_click = _click_ticket_or_retry(pt)
                        if res_click == "stop":
                            break
                        if res_click == "retry":
                            continue
                        ticket_flow_state = "gold_selected"
                        entry_ticket_clicked = False
                        gold_buy_commits += 1
                    elif ticket_act == "buy_gold_confirm":
                        if ticket_flow_state != "gold_selected":
                            if not _pause_for_manual_entry(
                                "请手动确认金币购票入场，进选牌后自动继续。",
                                "[竞技场] 未匹配金币购票前置状态，已转为等待手动入场。",
                            ):
                                break
                            continue
                        self._log(
                            "INFO",
                            f"[执行][竞技场] 确认使用 {gold_cost or 150} 金币购买旅店通票 ({pt[0]}, {pt[1]})",
                        )
                        res_click = _click_ticket_or_retry(pt)
                        if res_click == "stop":
                            break
                        if res_click == "retry":
                            continue
                        ticket_flow_state = "gold_purchased"
                        entry_ticket_clicked = False
                        toast_dismiss_clicked = False
                    elif ticket_act == "dismiss_ticket_toast":
                        if toast_dismiss_clicked:
                            if not _pause_for_manual_entry(
                                "已点击领取通票但界面未推进，请手动确认入场，进选牌后自动继续。",
                                "[竞技场] 确认领取已购通票后界面未推进，已转为等待手动入场。",
                            ):
                                break
                            continue
                        self._log("INFO", f"[执行][竞技场] 确认领取已购旅店通票 ({pt[0]}, {pt[1]})")
                        res_click = _click_ticket_or_retry(pt)
                        if res_click == "stop":
                            break
                        if res_click == "retry":
                            continue
                        toast_dismiss_clicked = True
                        ticket_flow_state = "gold_purchased"
                        gold_buy_commits = max(gold_buy_commits, max_gold_buys)
                        entry_ticket_clicked = False
                    elif ticket_act == "close_gold_shop":
                        if shop_closed_after_purchase:
                            if not _pause_for_manual_entry(
                                "已购票但商店弹窗未关闭，请手动关闭后入场，进选牌后自动继续。",
                                "[竞技场] 尝试关闭已购票商店弹窗后界面未变化，已转为等待手动入场。",
                            ):
                                break
                            continue
                        self._log("INFO", f"[执行][竞技场] 已购票完成，点击空白处关闭商店弹窗 ({pt[0]}, {pt[1]})")
                        res_click = _click_ticket_or_retry(pt)
                        if res_click == "stop":
                            break
                        if res_click == "retry":
                            continue
                        shop_closed_after_purchase = True
                        entry_ticket_clicked = False
                    else:
                        if not _pause_for_manual_entry(
                            "请手动完成竞技场入场，进选牌后自动继续。",
                            f"[竞技场] 未处理的入场状态（{ticket_act}），已转为等待手动入场。",
                        ):
                            break
                        continue

                    ticket_step_clicks += 1
                    if not self._sleep(1.8):
                        break
                    continue

                if perc.screen == "hero_confirm":
                    if not hero_pending:
                        if (perc.extra or {}).get("is_preview_modal"):
                            # Resumed after Ctrl+Q while Hearthstone is still on a blurred hero/legendary preview:
                            # click neutral backdrop to return to the 3 options so we re-score and pick cleanly.
                            self._set_stage("hero_confirm", "检测到断点恢复时的确认弹窗，返回三选一重新评分…")
                            self._log("INFO", "[执行][竞技场] 断点恢复：关闭预览弹窗返回三选一重新评分 (220, 220)")
                            self._click(220, 220)
                            if not self._sleep(1.0):
                                break
                            continue
                        self._stopped_reason = "unexpected_hero_confirmation"
                        break
                    hero_pending = False
                    self._reset_stability()
                    self._set_stage("hero_confirm", perc.note)
                    pt = perc.action_point or HERO_CONFIRM_DEFAULT_POINT
                    confirm_label = "传说组合包" if perc.draft_phase == "LEGENDARY_PACKAGE_PICK" else "所选英雄"
                    self._log("INFO", f"[执行][竞技场] 点击确认{confirm_label} ({pt[0]}, {pt[1]})")
                    self._click(pt[0], pt[1])
                    if not self._sleep(1.4):
                        break
                    continue

                if perc.screen in ("hero_pick", "legendary_pick", "card_pick") and perc.candidates:
                    phase = perc.draft_phase or ("HERO_PICK" if perc.screen == "hero_pick" else "CARD_PICK")
                    stage_key = "redraft_pick" if phase == "REDRAFT_PICK" else perc.screen
                    self._set_stage(stage_key, perc.note)
                    decision = self._evaluate_candidates(phase, perc.candidates, log_snap)
                    sig = (phase, tuple(c.card_id for c in perc.candidates))
                    if not self._confirm_candidate_stability(sig):
                        if not self._sleep(0.32):
                            break
                        continue

                    self._reset_stability()
                    chosen_cand = next(
                        (c for c in perc.candidates if c.slot == decision.chosen_slot),
                        perc.candidates[0],
                    )
                    click_pt = chosen_cand.click_point or SLOT_DEFAULT_POINTS[min(2, max(0, chosen_cand.slot))]
                    prev_seq = log_snap["pick_seq"]
                    self._log(
                        "INFO",
                        f"[执行][竞技场] 点击第 {chosen_cand.slot + 1} 号位「{chosen_cand.name_zh}」({click_pt[0]}, {click_pt[1]})",
                    )
                    if not self._click(*click_pt):
                        self._stopped_reason = "pick_click_failed"
                        break
                    hero_pending = perc.screen in ("hero_pick", "legendary_pick")
                    with self._lock:
                        self._picks_made += 1

                    if perc.screen in ("hero_pick", "legendary_pick"):
                        # Hero pick and Legendary Package pick pop up a Confirm ("选择") button
                        if not self._sleep(0.75):
                            break
                        self._wait_for_pick_advance(
                            prev_pick_seq=prev_seq,
                            prev_sig=sig,
                            chosen_cand=chosen_cand,
                            is_hero=(perc.screen == "hero_pick"),
                        )
                    else:
                        self._wait_for_pick_advance(
                            prev_pick_seq=prev_seq,
                            prev_sig=sig,
                            chosen_cand=chosen_cand,
                            is_hero=False,
                        )
                    continue

                if perc.screen == "redraft_cut":
                    self._reset_stability()
                    self._set_stage("redraft_cut", perc.note)
                    joined_raw = " ".join("".join(str(t).split()) for t in perc.raw_lines)
                    reached_30 = "30/30" in joined_raw or redraft_cuts_done >= 5
                    cur_cut_sig = tuple(c.card_id for c in perc.candidates)
                    if last_redraft_sig == cur_cut_sig:
                        redraft_stall_streak += 1
                    else:
                        redraft_stall_streak = 0
                        last_redraft_sig = cur_cut_sig

                    if redraft_stall_streak >= 3:
                        self._stopped_reason = "redraft_cut_manual_needed"
                        self._log(
                            "WARN",
                            "[竞技场] 战败编辑套牌（35剔5）连续点击后未检测到牌表变化，为防误操作已安全暂停，请手动确认调整至 30/30 后继续。",
                        )
                        break

                    if not reached_30 and perc.candidates:
                        rem_cuts = max(0, 5 - redraft_cuts_done) if redraft_cuts_done > 0 else None
                        decision = self._evaluate_candidates(
                            "REDRAFT_CUT",
                            perc.candidates,
                            log_snap,
                            redraft_cuts_remaining=rem_cuts,
                        )
                        cut_cand = (
                            next((c for c in perc.candidates if c.slot == decision.chosen_slot), None)
                            if decision.chosen_slot >= 0
                            else None
                        )
                        if cut_cand is None:
                            self._stopped_reason = "redraft_cut_manual_needed"
                            self._log(
                                "WARN",
                                f"[竞技场] 战败编辑套牌（35剔5）：目标剔除卡「{decision.chosen_name_zh or '未命中'}」当前不在可见列表中，已安全暂停防止误点。",
                            )
                            break
                        if cut_cand.click_point:
                            self._log(
                                "INFO",
                                f"[执行][竞技场] 战败编辑套牌（已剔 {redraft_cuts_done}/5）：尝试移除「{cut_cand.name_zh}」({cut_cand.click_point[0]}, {cut_cand.click_point[1]})",
                            )
                            if not self._click(cut_cand.click_point[0], cut_cand.click_point[1]):
                                self._stopped_reason = "redraft_cut_click_failed"
                                break
                            redraft_cuts_done += 1
                            if not self._sleep(0.9):
                                break
                            continue

                    if reached_30 and perc.action_point:
                        self._log("INFO", f"[执行][竞技场] 点击完成战败套牌编辑 ({perc.action_point[0]}, {perc.action_point[1]})")
                        if self._click(perc.action_point[0], perc.action_point[1]):
                            redraft_cuts_done = 0
                            last_redraft_sig = None
                        if not self._sleep(1.5):
                            break
                        continue

                    self._stopped_reason = "redraft_cut_manual_needed"
                    self._log(
                        "WARN",
                        "[竞技场] 战败编辑套牌页暂未确认 30/30 完成状态，已安全暂停，请手动完成套牌编辑后继续。",
                    )
                    break

                if perc.screen == "ready_up":
                    self._reset_stability()
                    self._set_stage("ready_up", perc.note)
                    if not self.config.auto_battle:
                        self._stopped_reason = "draft_completed"
                        self._log("SYS", "[竞技场] 30 张竞技场套牌已完成选牌，当前设置为「仅自动选牌」，已停在备战页。")
                        break
                    if self.stop_after_game and self._matches_played > 0:
                        self._stopped_reason = "stop_after_game"
                        self._log("SYS", "[竞技场] 已按「本局后停止」请求停在竞技场备战界面。")
                        break

                    if not perc.action_point or not self._start_match(perc.action_point):
                        if not self.stop_requested:
                            self._stopped_reason = "match_unconfirmed"
                        break
                    won = self._run_active_arena_match()
                    if self.stop_requested:
                        break
                    self._log("SYS", f"[竞技场] 对局结束（{'胜利' if won else '失利' if won is False else '已结算'}）")
                    if self.stop_after_game:
                        self._stopped_reason = "stop_after_game"
                        break
                    continue

                if perc.screen == "rewards":
                    self._reset_stability()
                    self._set_stage("rewards", perc.note)
                    pt = perc.action_point or (960, 860)
                    self._log("INFO", f"[执行][竞技场] 本轮竞技场结束，点击领取奖励 ({pt[0]}, {pt[1]})")
                    self._click(pt[0], pt[1])
                    if not self._sleep(2.0):
                        break
                    self.log_tracker.reset()
                    run_entered = False
                    ticket_flow_state = ""
                    get_more_clicked = False
                    entry_ticket_clicked = False
                    confirm_ticket_clicked = False
                    toast_dismiss_clicked = False
                    shop_closed_after_purchase = False
                    gold_buy_commits = 0
                    ticket_step_clicks = 0
                    ticket_blocked_streak = 0
                    ticket_click_fail_streak = 0
                    with self._lock:
                        self._optimistic_hero_class = ""
                    if not self.config.auto_new_ticket:
                        self._stopped_reason = "run_rewards_claimed"
                        self._log("SYS", "[竞技场] 本轮竞技场奖励已结算完毕，自动化已停止。")
                        break
                    continue

                # Unknown / transition animation screen
                self._reset_stability()
                self._set_stage(self._stage if self._stage != "initializing" else "launching_hs", perc.note)
                if not self._sleep(self.config.poll_interval_sec):
                    break
        finally:
            with self._lock:
                self._finished_at = time.time()
                if not self._stopped_reason:
                    self._stopped_reason = "stopped"
                self._stage = "stopped"

        return self.snapshot()
