# -*- coding: utf-8 -*-
"""Turn-end & mulligan-confirm OCR/DOM probes extracted from FSM_action."""

from __future__ import annotations

import sys
import time


def ocr_line_texts(lines) -> list:
    texts = []
    for line in lines or ():
        text = str(getattr(line, "text", "") or "").strip()
        if text:
            texts.append(text)
    return texts


def ocr_text_summary(lines) -> str:
    return " / ".join(ocr_line_texts(lines))


def turn_end_lines_ready(fsm, lines) -> bool:
    texts = []
    for line in lines or ():
        confidence = float(getattr(line, "confidence", 0.0) or 0.0)
        if confidence < fsm._TURN_END_MIN_CONFIDENCE:
            continue
        text = fsm.normalize_card_name(getattr(line, "text", "") or "")
        if text:
            texts.append(text)
    if not texts:
        return False
    joined = "".join(texts)
    if any(keyword in joined for keyword in fsm._TURN_END_OPPONENT_KEYWORDS):
        return False
    if any(keyword in joined for keyword in fsm._TURN_END_KEYWORDS):
        return True
    lowered = joined.lower()
    if "endturn" in lowered or "end turn" in lowered:
        return True
    return any(keyword in joined for keyword in fsm._TURN_END_TRUNCATED_KEYWORDS)


def turn_end_read_preview(fsm) -> str:
    texts = [str(text or "").strip() for text in (fsm._turn_end_last_lines or ())]
    texts = [text for text in texts if text]
    if not texts:
        texts = [
            part.strip()
            for part in str(fsm._turn_end_last_text or "").split(" / ")
            if part.strip()
        ]
    if not texts:
        return "没读到文字"
    if len(texts) <= 2:
        return f"{len(texts)} 行：{' / '.join(texts)}"
    return f"{len(texts)} 行，前 2 行：{' / '.join(texts[:2])} …"


def end_turn_button_present(fsm) -> bool:
    texts = []
    for box in (fsm._turn_end_button_box(), fsm._turn_end_fallback_box()):
        lines = fsm._ocr_lines(box, fsm._TURN_END_OCR_SCALE, "turn_end")
        if lines is None:
            continue
        read = ocr_line_texts(lines)
        for text in read:
            if text not in texts:
                texts.append(text)
        if turn_end_lines_ready(fsm, lines):
            fsm._turn_end_last_lines = read
            fsm._turn_end_last_text = ocr_text_summary(lines)
            return True
    fsm._turn_end_last_lines = texts
    fsm._turn_end_last_text = " / ".join(texts)
    return False


def box_dom_text_hint(fsm) -> str:
    if not (fsm._box_dom_dom_only and fsm._box_dom_dom_reader is not None):
        return ""
    try:
        stable_probe = getattr(fsm._box_dom_dom_reader, "read_stable_dom_text", None)
        probe = (
            stable_probe
            if callable(stable_probe)
            else fsm._box_dom_dom_reader.read_dom_text
        )
        return "盒子 DOM 已有推荐文本" if probe() else "盒子 DOM 暂无推荐文本"
    except Exception:
        return "盒子 DOM 读取失败"


def _hearthpilot_tasklist_turn_ready(fsm) -> bool:
    """In HearthPilot mode, PowerTaskList.DebugPrintPower directly reports when client animations finish into MAIN_ACTION."""
    if getattr(getattr(fsm, "recommendation_flow", None), "box_ai", True):
        return False
    try:
        getter = getattr(fsm, "get_decision_engine", None)
        engine = getter() if callable(getter) else None
        if engine is not None:
            sync_fn = getattr(engine, "sync_power_log", None)
            if callable(sync_fn):
                sync_fn()
        tracker = getattr(engine, "tracker", None)
        if tracker is None:
            return False
        if not (
            getattr(tracker, "has_task_list_stream", False)
            and tracker.is_our_main_turn()
            and tracker.client_animations_idle()
        ):
            return False
        if getattr(tracker, "has_visual_step_stream", False):
            wait_fn = getattr(tracker, "turn_start_wait_remaining", None)
            if callable(wait_fn):
                clock_fn = getattr(engine, "_clock", None)
                now = float(clock_fn()) if callable(clock_fn) else float(time.monotonic())
                rem = wait_fn(now, settle_delay=0.0)
                if rem is None or rem > 0.0:
                    return False
        return True
    except Exception:
        return False


def player_turn_ready(fsm, snapshot) -> bool:
    turn = snapshot.game_num_turns_in_play
    probe_key = (fsm.log_state.game_generation, turn)
    if fsm.player_turn_ready_key == probe_key:
        return True
    if _hearthpilot_tasklist_turn_ready(fsm):
        fsm.player_turn_ready_key = probe_key
        if turn is not None and int(turn) > 0:
            fsm.manual_controller.output(f"[SYS] 回合 {int(turn)} 客户端动画已就绪（PowerTaskList），开始执行策略推荐。")
        else:
            fsm.manual_controller.output("[SYS] 客户端动画已就绪（PowerTaskList），开始执行策略推荐。")
        fsm._on_player_turn_became_ready(snapshot, probe_key)
        return True
    now = fsm.time.monotonic()
    if fsm._turn_ready_probe_key != probe_key:
        fsm._turn_ready_probe_key = probe_key
        fsm._turn_ready_next_probe_at = now
    if now < fsm._turn_ready_next_probe_at:
        return False
    interval = float(fsm.recommendation_config.turn_start_probe_interval_seconds)
    if not getattr(getattr(fsm, "recommendation_flow", None), "box_ai", True):
        interval = min(interval, 0.35)
    fsm._turn_ready_next_probe_at = now + interval
    fsm._turn_end_last_text = ""
    fsm._turn_end_last_lines = []
    if not fsm.end_turn_button_present():
        seen = turn_end_read_preview(fsm)
        dom_hint = box_dom_text_hint(fsm)
        if dom_hint:
            seen = f"{seen}；{dom_hint}"
        # Throttle identical "waiting_turn_end_button" diagnostics within the same turn
        # so 2s polling doesn't flood battle logs (log 1st, every 10th, or on text change).
        prev_key = getattr(fsm, "_turn_end_log_key", None)
        prev_seen = getattr(fsm, "_turn_end_log_seen", None)
        count = int(getattr(fsm, "_turn_end_log_count", 0) or 0) + 1
        if prev_key != probe_key or prev_seen != seen:
            count = 1
        fsm._turn_end_log_key = probe_key
        fsm._turn_end_log_seen = seen
        fsm._turn_end_log_count = count
        if count == 1 or count % 10 == 0:
            fsm._report_automation_diagnostic(
                "waiting_turn_end_button",
                f"[SYS] 尚未检测到「结束回合」（OCR 读到：{seen}），每 {interval:g}s 复查一次。",
            )
        return False
    fsm.player_turn_ready_key = probe_key
    if turn is not None and int(turn) > 0:
        fsm.manual_controller.output(f"[SYS] 回合 {int(turn)} 已检测到「结束回合」，开始本轮推荐读取。")
    else:
        fsm.manual_controller.output("[SYS] 已检测到「结束回合」，开始本轮推荐读取。")
    fsm._on_player_turn_became_ready(snapshot, probe_key)
    return True


def ocr_confirm_button_present(fsm) -> bool:
    try:
        import cv2
        import numpy as np
        from PIL import ImageGrab
    except Exception:
        return False
    try:
        from hshelm_operator.viewport.display_mapping import box_to_screen, display_mapping

        box = fsm.recommendation_config.mulligan_confirm_roi
        screen_box = box_to_screen(box, display_mapping())
        if sys.platform == "darwin":
            from hshelm_operator.core.adapters.platform.macos import grab_screen_region_bgr
            img = grab_screen_region_bgr(tuple(int(v) for v in screen_box))
        else:
            with ImageGrab.grab(
                bbox=tuple(int(v) for v in screen_box), all_screens=False
            ) as shot:
                rgb = np.asarray(shot)
            img = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        evidence = fsm.mulligan_reader.backend.recognize(
            img, f"confirm-{time.time():.3f}", "confirm"
        )
    except Exception:
        return False
    return any("确认" in line.text and line.confidence >= 0.5 for line in evidence.lines)


def log_mulligan_confirm_present(fsm) -> bool | None:
    state = fsm.log_state
    if not getattr(state, "available", False):
        return None
    if getattr(state, "is_my_mulligan_done", False):
        return False
    if getattr(state, "is_my_mulligan_input", False):
        return True
    return None


def confirm_button_present(fsm) -> bool:
    log_verdict = fsm._log_mulligan_confirm_present()
    if log_verdict is not None:
        return log_verdict
    if fsm._box_dom_mulligan_reader is not None:
        try:
            raw = fsm._box_dom_mulligan_reader.read_raw_text(
                fsm._BOX_DOM_CONFIRM_PREFER
            )
        except Exception:
            raw = ""
        if (
            raw
            and any(word in raw for word in fsm._BOX_DOM_CONFIRM_WORDS)
            and any(word in raw for word in fsm._BOX_DOM_MULLIGAN_WORDS)
        ):
            return True
        if not fsm._box_dom_ocr_fallback:
            return False
    return fsm._ocr_confirm_button_present()


def wait_confirm_panel_ready(fsm, timeout=None, interval=None, probe=None, sleep=None) -> bool:
    timeout = (
        fsm._MULLIGAN_PANEL_WAIT_SECONDS if timeout is None else float(timeout)
    )
    interval = (
        fsm._MULLIGAN_PANEL_POLL_SECONDS if interval is None else float(interval)
    )
    probe = fsm.confirm_button_present if probe is None else probe
    sleep = fsm.time.sleep if sleep is None else sleep
    interval = max(0.01, interval)
    attempts = max(1, int(round(timeout / interval)) + 1)
    for index in range(attempts):
        if fsm.quitting_flag:
            sys.exit(0)
        if probe():
            return True
        if index + 1 < attempts:
            sleep(interval)
    return False
