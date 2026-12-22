"""Dual-platform (macOS Apple Vision + Windows PaddleOCR) Arena UI stage & 3-slot candidate perception.

All coordinates operate in canonical `1920x1080` client-relative space (`battle_entry.to_reference`),
so arbitrary window resolutions and Retina/Windows DPI scaling map identically across platforms.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from hshelm_protocol import ArenaMode, DraftCandidate, DraftPhase

from .card_catalog import CardCatalog, class_label, default_catalog

REFERENCE_SIZE = (1920, 1080)

# Main Menu "竞技模式" fallback point (measured in battle_entry.py: traditional=(961,330), BG=(961,407), Arena=(960,482))
MAIN_MENU_ARENA_POINT = (960, 482)

# Canonical 1920x1080 3-slot draft columns (offset left of center due to right-hand deck list sidebar x=1390..1780)
SLOT_COLUMNS: tuple[tuple[int, int], ...] = (
    (335, 680),   # Slot 0 (Left, center ~515)
    (680, 1005),  # Slot 1 (Center, center ~845)
    (1005, 1355), # Slot 2 (Right, center ~1175)
)
SLOT_DEFAULT_POINTS: tuple[tuple[int, int], ...] = (
    (518, 470),
    (845, 470),
    (1172, 470),
)
HERO_CONFIRM_DEFAULT_POINT = (960, 815)
ARENA_READY_START_DEFAULT_POINT = (1050, 885)
SAFE_MOUSE_PARK_POINT = (155, 145)

_RUNESTONE_TEXT_KWS: tuple[str, ...] = ("符文石", "宝珠", "￥", "¥", "$", "rmb", "人民币", "现金")
_RUNESTONE_PRICE_RE = re.compile(
    r"^(?:购买|使用|消耗|花费)?(?:12|24|120|128|200|240|268|400)(?:符文石|宝珠|枚|元)?$",
    re.IGNORECASE,
)
_GOLD_ICON_PREFIX_RE = re.compile(r"^[Oo●•◎©④×*+]+(?=(?:150|300))")
_GOLD_PRICE_BTN_RE = re.compile(
    r"^(?:购买|使用|消耗|花费|金币|金)?(150|300)(?:金币|金|g|G|购买|入场)?$"
)
_INSUFFICIENT_GOLD_KWS: tuple[str, ...] = (
    "金币不足",
    "没有足够的金币",
    "金币不够",
    "余额不足",
    "无法购买",
    "购买失败",
)
_REAL_MONEY_SHOP_KWS: tuple[str, ...] = ("充值", "合集", "礼包", "战令", "人民币", "现金")
_STARTUP_SPLASH_KWS: tuple[str, ...] = (
    "健康游戏忠告",
    "抵制不良游戏",
    "拒绝盗版游戏",
    "注意自我保护",
    "谨防受骗上当",
    "适度游戏益脑",
    "沉迷游戏伤身",
    "合理安排时间",
    "享受健康生活",
    "健康准则",
    "行为准则",
    "出版物号",
    "版署批号",
    "出版单位",
    "审批文号",
    "著作权人",
    "适龄提示",
    "正在加载",
    "正在登录",
)
_SPLASH_START_KWS: tuple[str, ...] = ("点击开始", "點擊開始", "clicktostart", "taptostart")


@dataclass(frozen=True)
class ArenaScreenPerception:
    """Structured perception result for a single 1920x1080 Arena client frame."""

    screen: str
    # "main_menu" | "mode_select" | "ticket_entry" | "hero_confirm" | "hero_pick"
    # | "legendary_pick" | "card_pick" | "redraft_cut" | "ready_up" | "rewards" | "unknown"
    draft_phase: Optional[DraftPhase] = None
    candidates: tuple[DraftCandidate, ...] = ()
    action_point: Optional[tuple[int, int]] = None
    secondary_point: Optional[tuple[int, int]] = None
    raw_lines: tuple[str, ...] = ()
    note: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def _quad_center(box: Any) -> tuple[int, int]:
    try:
        xs = [float(pt[0]) for pt in box]
        ys = [float(pt[1]) for pt in box]
        return int(round(sum(xs) / len(xs))), int(round(sum(ys) / len(ys)))
    except Exception:
        return (960, 540)


def _slot_for_x(cx: int) -> Optional[int]:
    for idx, (x0, x1) in enumerate(SLOT_COLUMNS):
        if x0 <= cx < x1:
            return idx
    return None


def _compact(text: str) -> str:
    return "".join(str(text or "").split())


def _strip_edge_symbols(text: str) -> str:
    return re.sub(r"^[^0-9A-Za-z\u4e00-\u9fff]+|[^0-9A-Za-z\u4e00-\u9fff]+$", "", _compact(text))


def _dedupe_points(pts: list[tuple[int, int]], radius: float = 44.0) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for pt in pts:
        if all(math.hypot(pt[0] - ox, pt[1] - oy) >= radius for ox, oy in out):
            out.append(pt)
    return out


class ArenaVisionPerceiver:
    """Cross-platform Arena screen classifier and 3-slot card/hero OCR recognizer."""

    def __init__(
        self,
        *,
        ocr_backend: Any = None,
        catalog: Optional[CardCatalog] = None,
    ) -> None:
        self._ocr_backend = ocr_backend
        self._catalog = catalog

    @property
    def catalog(self) -> Optional[CardCatalog]:
        if self._catalog is None:
            self._catalog = default_catalog()
        return self._catalog

    def _get_ocr(self) -> Any:
        if self._ocr_backend is None:
            from hshelm_strategies.hsbox.ocr.paddle_adapter import PaddleOcrAdapter

            self._ocr_backend = PaddleOcrAdapter()
        return self._ocr_backend

    def warmup_async(self) -> None:
        ocr = self._get_ocr()
        warmup = getattr(ocr, "warmup_async", None)
        if callable(warmup):
            try:
                warmup()
            except Exception:
                pass

    def draft_sidebar_phase(self, frame: Any) -> Optional[str]:
        """Read Arena screen evidence without scoring cards or driving input."""
        from hshelm_operator.actuator import battle_entry

        ref = battle_entry.to_reference(frame)
        lines = self._recognize_roi(ref, (350, 45, 1830, 1000), tag="arena_sidebar")
        upper = [_compact(text) for text, confidence, (_, y) in lines if confidence >= 0.45 and y < 315]
        if any(text in ("竞技模式", "切换模式", "普通竞技场", "地下竞技场") for text in upper):
            if any("通票" in _compact(text) and confidence >= 0.45 and x >= 1320
                   for text, confidence, (x, _) in lines):
                return "TICKET_ENTRY"
        headings = [_compact(text) for text, confidence, (x, y) in lines
                    if confidence >= 0.55 and 420 <= x <= 1320 and y < 350]
        if any("选" in text and "英雄" in text for text in headings):
            return "HERO_PICK"
        if any("传说团队" in title or "选择传说" in title or "选一张传说" in title for title in headings):
            return "LEGENDARY_PACKAGE_PICK"

        for text, confidence, (x, _) in lines:
            counter = re.fullmatch(r"(\d{1,2})/30", _compact(text))
            if confidence >= 0.6 and x >= 1350 and counter and int(counter[1]) < 30:
                if any("选牌" in title or "为你的套牌选择" in title or ("选" in title and ("卡牌" in title or "一张" in title))
                       for title in headings):
                    return "CARD_PICK"
        return None

    def _recognize_roi(
        self,
        ref_frame: Any,
        roi: tuple[int, int, int, int],
        *,
        scale: float = 1.0,
        tag: str = "arena",
    ) -> list[tuple[str, float, tuple[int, int]]]:
        """Run OCR on `roi=(l, t, r, b)` of a 1920x1080 frame and return `(text, conf, (cx, cy))` in 1920x1080 coords."""
        if ref_frame is None:
            return []
        l, t, r, b = roi
        h, w = ref_frame.shape[:2]
        x0, y0 = max(0, int(l)), max(0, int(t))
        x1, y1 = min(w, int(r)), min(h, int(b))
        if x1 - x0 < 8 or y1 - y0 < 8:
            return []
        crop = ref_frame[y0:y1, x0:x1]
        eff_scale = float(scale or 1.0)
        if eff_scale != 1.0:
            import cv2

            crop = cv2.resize(crop, None, fx=eff_scale, fy=eff_scale, interpolation=cv2.INTER_CUBIC)
        evidence = self._get_ocr().recognize(crop, f"{tag}", tag)
        out: list[tuple[str, float, tuple[int, int]]] = []
        for ln in getattr(evidence, "lines", ()) or ():
            txt = str(getattr(ln, "text", "") or "").strip()
            conf = float(getattr(ln, "confidence", 0.0) or 0.0)
            if not txt or conf < 0.38:
                continue
            lx, ly = _quad_center(getattr(ln, "box", ()))
            gx = x0 + int(round(lx / eff_scale))
            gy = y0 + int(round(ly / eff_scale))
            out.append((txt, conf, (gx, gy)))
        return out

    def _resolve_ticket_action_from_lines(
        self,
        work_lines: list[tuple[str, float, tuple[int, int]]],
        pay_text: str,
        *,
        target_mode: ArenaMode,
        ticket_flow_state: str,
    ) -> tuple[Optional[tuple[int, int]], str, Optional[int], str]:
        """Resolve `(action_point, ticket_action, gold_cost, note)` for Tavern Ticket entry or Gold ticket purchase.

        Safety invariants:
        - Strictly blocks Runestones (`符文石` / `12` / `24` / `200`) and real-money (`￥` / `充值` / `礼包`) both by text and 48px spatial margin.
        - Stops immediately on `金币不足` / `没有足够的金币`.
        - Gold purchase requires an explicit authorized Gold price (`150` for Normal; `300` or `150` for Underground).
        - Supports both 1-click direct Gold price buttons (`150` / `150金币`) and 2-step Radio (`150金币`) + `购买` dialogs.
        """
        if any(k in pay_text for k in _INSUFFICIENT_GOLD_KWS):
            return None, "insufficient_gold", None, "检测到金币不足，无法使用金币购买旅店通票"

        if any(k in pay_text for k in _REAL_MONEY_SHOP_KWS):
            return None, "blocked_real_money", None, "检测到充值或商城礼包提示，已拦截自动点击"

        hazard_points: list[tuple[int, int]] = []
        for txt, _conf, pt in work_lines:
            ct = _compact(txt)
            stripped = re.sub(r"^[^0-9A-Za-z\u4e00-\u9fff]+|[^0-9A-Za-z\u4e00-\u9fff]+$", "", ct)
            if any(k in ct.lower() for k in _RUNESTONE_TEXT_KWS) or (
                stripped and _RUNESTONE_PRICE_RE.match(stripped)
            ):
                hazard_points.append(pt)

        def _is_safe_pt(pt: tuple[int, int]) -> bool:
            return all(math.hypot(pt[0] - hx, pt[1] - hy) >= 48.0 for hx, hy in hazard_points)

        is_ticket_shop_modal = (
            "炉石传说：旅店通票" in pay_text
            or "炉石传说:旅店通票" in pay_text
            or "11张通票" in pay_text
            or "25张通票" in pay_text
            or ("1张通票" in pay_text and "2张通票" in pay_text)
        )
        is_arena_lobby_inventory = (
            "获取更多" in pay_text
            or "獲取更多" in pay_text
            or "最佳奖励" in pay_text
            or "欢迎来到竞技模式" in pay_text
            or "5胜或2负" in pay_text
        )
        has_ug = "地下竞技场" in pay_text or "地下" in pay_text
        has_nm = any(k in pay_text for k in ("普通竞技场", "普通竞技模式", "普通模式", "普通"))
        has_2_cost = (
            any(k in pay_text for k in ("使用2张", "消耗2张", "2入场", "入场2", "300金币"))
            or (
                (not is_ticket_shop_modal)
                and (not is_arena_lobby_inventory)
                and any(k in pay_text for k in ("2张旅店通票", "2张通票"))
            )
        )
        has_1_cost = any(
            k in pay_text for k in ("1张旅店通票", "1张通票", "使用1张", "消耗1张", "1入场", "入场1", "150金币")
        )
        has_hero_pick_heading = any(
            _strip_edge_symbols(t) in ("选择英雄", "选择你的英雄", "选择一个英雄", "选择一位英雄")
            for t, _c, _pt in work_lines
        )
        header_ug = any(
            "地下" in _compact(t)
            for t, _c, pt in work_lines
            if pt[1] < 250 and 480 <= pt[0] <= 1440
        )
        header_nm = any(
            ("普通" in _compact(t) or _compact(t) in ("竞技模式", "竞技场")) and "地下" not in _compact(t)
            for t, _c, pt in work_lines
            if pt[1] < 250 and 480 <= pt[0] <= 1440
        )

        has_money_or_shop = any(k in pay_text for k in ("金币", "符文石", "购买", "支付", "充值", "￥", "¥"))

        # Dual-mode side-by-side cards with an entry button: select target mode card first
        if (
            has_nm
            and has_ug
            and not has_money_or_shop
            and not header_ug
            and not header_nm
            and not has_1_cost
            and not has_2_cost
            and ticket_flow_state == ""
        ):
            wanted = "地下" if target_mode == "underground" else "普通"
            mode_btns = _dedupe_points([
                pt
                for t, conf, pt in work_lines
                if _compact(t) in (wanted, wanted + "竞技场", wanted + "竞技模式")
                and conf >= 0.60
                and 260 <= pt[1] <= 720
                and _is_safe_pt(pt)
            ])
            if len(mode_btns) == 1:
                return mode_btns[0], "select_mode", None, f"入场前切换至{wanted}竞技场"

        if target_mode == "underground":
            mode_mismatch = (
                (has_nm and not has_ug)
                or (header_nm and not header_ug)
                or (
                    has_1_cost
                    and not has_2_cost
                    and "购买" not in pay_text
                    and "金币" not in pay_text
                    and "150" not in pay_text
                )
            )
        else:
            # On Normal Arena, a corner button like "切换模式 / 地下竞技场" can mention "地下" without being inside Underground.
            ug_only_switch_hint = (
                has_ug
                and not header_ug
                and not has_2_cost
                and any(k in pay_text for k in ("切换模式", "0张通票", "0张旅店通票", "最佳奖励"))
            )
            mode_mismatch = (
                (has_ug and not ug_only_switch_hint and not has_nm and not header_nm and not has_1_cost)
                or (header_ug and not header_nm)
                or has_2_cost
            )
        if mode_mismatch:
            return None, "wrong_mode", None, "当前竞技场模式与目标模式不一致，已拦截点击"

        if (
            any(k in pay_text for k in ("购买完成", "购买成功", "已获得", "领取成功"))
            and not has_hero_pick_heading
            and not any(k in pay_text.lower() for k in _RUNESTONE_TEXT_KWS)
        ):
            toast_btns = _dedupe_points([
                pt
                for t, conf, pt in work_lines
                if _strip_edge_symbols(t) in ("确定", "确认", "继续", "完成", "领取")
                and conf >= 0.45
                and 640 <= pt[0] <= 1280
                and 560 <= pt[1] <= 960
                and _is_safe_pt(pt)
            ])
            if len(toast_btns) == 1:
                return toast_btns[0], "dismiss_ticket_toast", None, "购票完成，点击「确定」关闭提示"

        if ticket_flow_state == "gold_purchased" and is_ticket_shop_modal and not has_hero_pick_heading:
            return (220, 420), "close_gold_shop", None, "已购票完成，关闭商店弹窗返回竞技场"

        # 1) Gold Purchase Modal (150 Gold for Normal; 300 or 150 Gold for Underground)
        allowed_gold = ("150",) if target_mode == "normal" else ("300", "150")
        gold_hits: list[tuple[str, tuple[int, int]]] = []
        for txt, conf, pt in work_lines:
            if conf < 0.45 or not (420 <= pt[0] <= 1520 and 350 <= pt[1] <= 955) or not _is_safe_pt(pt):
                continue
            ct = _compact(txt)
            if len(ct) > 14 or any(k in ct.lower() for k in _RUNESTONE_TEXT_KWS) or "12" in ct or "24" in ct:
                continue
            cleaned = _GOLD_ICON_PREFIX_RE.sub("", ct).strip("[]【】()（）·.,，:：")
            m = _GOLD_PRICE_BTN_RE.match(cleaned)
            if m and m.group(1) in allowed_gold:
                gold_hits.append((m.group(1), pt))

        if gold_hits and any(k in pay_text for k in ("通票", "门票", "入场", "竞技", "购买", "金币")):
            best_amt, best_gold_pt = max(
                gold_hits,
                key=lambda item: (1 if (item[0] == "300" and target_mode == "underground") else 0, item[1][1]),
            )
            buy_btns = _dedupe_points([
                pt
                for t, conf, pt in work_lines
                if _strip_edge_symbols(t) in ("购买", "立即购买", "确认", "确定", "金币购买", "使用金币购买")
                and conf >= 0.45
                and 520 <= pt[0] <= 1400
                and 580 <= pt[1] <= 960
                and _is_safe_pt(pt)
                and math.hypot(pt[0] - best_gold_pt[0], pt[1] - best_gold_pt[1]) >= 28.0
            ])
            if ticket_flow_state == "gold_selected" and len(buy_btns) == 1:
                return (
                    buy_btns[0],
                    "buy_gold_confirm",
                    int(best_amt),
                    f"确认使用 {best_amt} 金币购买旅店通票",
                )
            return (
                best_gold_pt,
                "buy_gold_select",
                int(best_amt),
                f"识别到 {best_amt} 金币购买旅店通票按钮",
            )

        if (
            ticket_flow_state == "gold_selected"
            and not has_hero_pick_heading
            and any(k in pay_text for k in ("150", "旅店通票", "通票"))
            and not any(k in pay_text.lower() for k in _RUNESTONE_TEXT_KWS)
        ):
            confirm_buy_btns = _dedupe_points([
                pt
                for t, conf, pt in work_lines
                if _strip_edge_symbols(t) in ("购买", "立即购买", "确认", "确定", "金币购买", "使用金币购买")
                and conf >= 0.45
                and 520 <= pt[0] <= 1400
                and 540 <= pt[1] <= 960
                and _is_safe_pt(pt)
            ])
            if len(confirm_buy_btns) == 1:
                return (
                    confirm_buy_btns[0],
                    "buy_gold_confirm",
                    150 if target_mode == "normal" else None,
                    "确认使用金币购买旅店通票",
                )

        # 1b) Zero-ticket Arena entry screen ("0张通票" + "获取更多") -> open Gold purchase modal.
        # Note: Do NOT gate on `not has_money_or_shop`, because lines on the Arena lobby (e.g.
        # reward/currency text containing "金币"/"购买") routinely set `has_money_or_shop=True`,
        # while clicking "获取更多" never spends currency directly and still enforces `_is_safe_pt`.
        # Also use `has_hero_pick_heading` instead of `"选择英雄" not in pay_text`, because the
        # Arena lobby welcome banner reads "选择英雄，从我们提供的卡牌中选牌构筑套牌！".
        zero_tickets = any(k in pay_text for k in ("0张通票", "0张旅店通票", "没有旅店通票", "通票不足"))
        if zero_tickets and not has_hero_pick_heading:
            get_more_matches = _dedupe_points([
                pt
                for t, conf, pt in work_lines
                if _strip_edge_symbols(t) in ("获取更多", "獲取更多", "获取通票", "购买通票")
                and conf >= 0.45
                and 200 <= pt[0] <= 1860
                and 120 <= pt[1] <= 985
                and _is_safe_pt(pt)
            ])
            if len(get_more_matches) == 1:
                return (
                    get_more_matches[0],
                    "open_gold_shop",
                    None,
                    "检测到 0 张旅店通票，识别到「获取更多」按钮",
                )
            return None, "zero_tickets", None, "检测到当前账号 0 张旅店通票"

        # 2) Existing Tavern Ticket Entry / Post-Purchase Claim Toast
        if not has_money_or_shop and not has_hero_pick_heading:
            count = 2 if target_mode == "underground" else 1
            explicit_btns = {
                f"使用{count}张旅店通票",
                f"使用{count}张通票",
                f"消耗{count}张旅店通票",
                f"消耗{count}张通票",
                f"{count}入场",
                f"入场{count}",
                f"x{count}入场",
                f"×{count}入场",
            }
            if target_mode == "normal" and not has_ug:
                explicit_btns.add("使用旅店通票")

            mode_ok_for_entry = has_ug if target_mode == "underground" else (not has_ug or has_nm or header_nm)
            if mode_ok_for_entry:
                explicit_matches = _dedupe_points([
                    pt
                    for t, conf, pt in work_lines
                    if _compact(t) in explicit_btns
                    and conf >= 0.45
                    and 540 <= pt[0] <= 1760
                    and 580 <= pt[1] <= 985
                    and _is_safe_pt(pt)
                ])
                if len(explicit_matches) == 1:
                    return explicit_matches[0], "enter_ticket", None, "识别到使用旅店通票入场按钮"

                entry_matches = _dedupe_points([
                    pt
                    for t, conf, pt in work_lines
                    if _compact(t) in ("入场", "报名", "立即入场")
                    and conf >= 0.45
                    and 540 <= pt[0] <= 1760
                    and 580 <= pt[1] <= 985
                    and _is_safe_pt(pt)
                ])
                if len(entry_matches) == 1:
                    return entry_matches[0], "enter_ticket", None, "识别到竞技场入场按钮"

                # Real CN Normal Arena lobby bottom-right round glowing entry button ("1 / 通票")
                has_available_tickets = (not zero_tickets) and bool(
                    re.search(r"(?<![0-9])[1-9]\d*张(?:旅店)?通票", pay_text)
                )
                if target_mode == "normal" and not has_ug and has_available_tickets:
                    round_ticket_btns = _dedupe_points([
                        (pt[0], max(740, pt[1] - 32))
                        for t, conf, pt in work_lines
                        if _strip_edge_symbols(t) in ("通票", "1通票", "1张通票")
                        and conf >= 0.45
                        and 1340 <= pt[0] <= 1660
                        and 720 <= pt[1] <= 930
                        and _is_safe_pt(pt)
                    ])
                    if len(round_ticket_btns) == 1:
                        return round_ticket_btns[0], "enter_ticket", None, "识别到普通竞技场通票入场按钮"

                    # The dark embossed "通票" label inside the glowing round button is often
                    # skipped by OCR even at 1.8x zoom. When we have confirmed >=1 owned ticket
                    # AND at least two Normal Arena lobby landmarks, anchor the round button
                    # directly below the "N张通票" counter at canonical y=815.
                    lobby_landmarks = sum(
                        1
                        for k in ("最佳奖励", "欢迎来到竞技模式", "欢迎来到竟技模式", "5胜或2负", "获取更多", "獲取更多")
                        if k in pay_text
                    )
                    if lobby_landmarks >= 2:
                        ticket_count_pts = [
                            pt
                            for t, conf, pt in work_lines
                            if conf >= 0.45
                            and re.search(r"(?<![0-9])[1-9]\d*张(?:旅店)?通票", _compact(t))
                            and 1320 <= pt[0] <= 1700
                            and 380 <= pt[1] <= 660
                        ]
                        if ticket_count_pts:
                            anchor_x = max(1380, min(1580, int(ticket_count_pts[0][0]) + 6))
                            anchor_pt = (anchor_x, 802)
                            if _is_safe_pt(anchor_pt):
                                return anchor_pt, "enter_ticket", None, "识别到普通竞技场通票入场按钮"

            if ticket_flow_state in ("entry_clicked", "gold_selected", "gold_purchased"):
                confirm_matches = _dedupe_points([
                    pt
                    for t, conf, pt in work_lines
                    if _compact(t) in ("确认", "确定", "使用", "继续", "完成", "领取")
                    and conf >= 0.45
                    and 640 <= pt[0] <= 1280
                    and 600 <= pt[1] <= 960
                    and _is_safe_pt(pt)
                ])
                if len(confirm_matches) == 1:
                    act = (
                        "dismiss_ticket_toast"
                        if ticket_flow_state in ("gold_selected", "gold_purchased")
                        else "confirm_ticket"
                    )
                    return confirm_matches[0], act, None, "识别到旅店通票确认按钮"

        return None, "blocked", None, "识别到竞技场入场或支付提示"

    def inspect_frame(
        self,
        frame_bgr: Any,
        *,
        target_mode: ArenaMode = "underground",
        hero_class: str = "",
        drafted_count: int = 0,
        draft_mode_log: str = "",
        pool_ids: Optional[frozenset[str]] = None,
        package_lookup: Optional[Callable[[str], tuple[str, ...]]] = None,
        ticket_flow_state: str = "",
    ) -> ArenaScreenPerception:
        """Classify the current 1920x1080 Hearthstone frame and resolve actionable points/candidates."""
        from hshelm_operator.actuator import battle_entry

        ref = battle_entry.to_reference(frame_bgr)
        if ref is None:
            return ArenaScreenPerception(screen="unknown", note="未获取到炉石画面")

        # 1) Fast template check for Main Menu ("传统对战")
        menu_info = battle_entry.identify(ref)
        lines = self._recognize_roi(ref, (180, 60, 1820, 1020), scale=1.0, tag="arena_full")
        raw_texts = tuple(txt for txt, _, _ in lines)
        joined = " ".join(_compact(t) for t in raw_texts)

        # Payment evidence always vetoes background buttons, including generic modals.
        # Strip collectible card name "免票入场" (DMF_113) so drafting it never false-triggers ticket_entry.
        pay_joined = joined.replace("免票入场", "")
        money = any(k in pay_joined for k in ("金币", "符文石", "购买", "支付", "充值"))
        if money or any(k in pay_joined for k in ("通票", "门票", "通行证", "入场", "扣费")):
            act_pt, ticket_act, gold_cost, ticket_note = self._resolve_ticket_action_from_lines(
                lines,
                pay_joined,
                target_mode=target_mode,
                ticket_flow_state=ticket_flow_state,
            )
            if (
                act_pt is None
                and ticket_act in ("blocked", "zero_tickets")
                and any(k in pay_joined for k in ("通票", "入场", "购买", "金币"))
            ):
                sub_lines = self._recognize_roi(ref, (440, 260, 1780, 980), scale=1.8, tag="arena_ticket_roi")
                if sub_lines:
                    seen_keys = {(_compact(t), pt[0] // 16, pt[1] // 16) for t, _c, pt in lines}
                    merged = list(lines)
                    for t, c, pt in sub_lines:
                        key = (_compact(t), pt[0] // 16, pt[1] // 16)
                        if key not in seen_keys:
                            seen_keys.add(key)
                            merged.append((t, c, pt))
                    if len(merged) > len(lines):
                        raw_texts = tuple(txt for txt, _, _ in merged)
                        merged_pay = " ".join(_compact(t) for t in raw_texts).replace("免票入场", "")
                        act_pt, ticket_act, gold_cost, ticket_note = self._resolve_ticket_action_from_lines(
                            merged,
                            merged_pay,
                            target_mode=target_mode,
                            ticket_flow_state=ticket_flow_state,
                        )
            return ArenaScreenPerception(
                screen="ticket_entry",
                draft_phase="LOBBY",
                raw_lines=raw_texts,
                action_point=act_pt,
                note=ticket_note,
                extra={"ticket_action": ticket_act, "gold_cost": gold_cost},
            )

        # Startup / loading / CN health-advisory splash screen (must run BEFORE deck_select, because
        # "点击开始" contains "开始" and dark wooden tavern doors can trigger battle_entry's deck-slot heuristic).
        has_splash_text = any(k in joined for k in _STARTUP_SPLASH_KWS)
        splash_start_pt: Optional[tuple[int, int]] = None
        for txt, conf, pt in lines:
            ct_low = _compact(txt).lower()
            if conf >= 0.45 and any(k in ct_low for k in _SPLASH_START_KWS):
                splash_start_pt = pt
                break
        if (has_splash_text or splash_start_pt is not None) and "传统对战" not in joined and "竞技模式" not in joined:
            if splash_start_pt is not None:
                return ArenaScreenPerception(
                    screen="loading",
                    action_point=splash_start_pt,
                    raw_lines=raw_texts,
                    note="识别到启动画面「点击开始」，正在进入主界面…",
                )
            return ArenaScreenPerception(
                screen="loading",
                raw_lines=raw_texts,
                note="炉石正在启动加载（健康游戏忠告），等待进入主界面…",
            )

        is_arena_draft_heading = (
            draft_mode_log == "DRAFTING"
            or any(k in joined for k in ("构筑套牌", "为你的套牌选择", "传说团队", "选择一张", "选一张", "选择英雄"))
        )
        if not is_arena_draft_heading and (menu_info.get("state") == "deck_select" or "选择套牌" in joined):
            return ArenaScreenPerception(screen="unknown", raw_lines=raw_texts, note="当前为天梯套牌选择页")

        for text, _, pt in lines:
            if _compact(text) in ("确认", "确定", "选择") and 560 <= pt[0] <= 1260 and 620 <= pt[1] <= 940:
                if ("选择英雄" in joined or "英雄技能" in joined or "包含卡牌" in joined) and "竞技场" not in joined:
                    is_leg_confirm = "包含卡牌" in joined
                    is_preview_modal = ("英雄技能" in joined) or is_leg_confirm
                    return ArenaScreenPerception(
                        screen="hero_confirm",
                        draft_phase="LEGENDARY_PACKAGE_PICK" if is_leg_confirm else "HERO_PICK",
                        action_point=pt,
                        raw_lines=raw_texts,
                        extra={"is_preview_modal": is_preview_modal},
                        note="识别到传说组合包确认按钮" if is_leg_confirm else "识别到英雄确认按钮",
                    )
                if _compact(text) in ("确认", "确定"):
                    return ArenaScreenPerception(screen="unknown", raw_lines=raw_texts, note="等待手动处理确认框")

        # Main Menu detection (either verified template/OCR "传统对战" OR OCR sees "传统对战" + sibling menu button)
        menu_trad_visible = bool((menu_info.get("traditional") or {}).get("visible"))
        ocr_main_menu = "传统对战" in joined and any(
            k in joined for k in ("竞技模式", "酒馆战棋", "其他模式", "其它模式", "乱斗模式")
        )
        if (menu_info.get("state") == "main_menu" and menu_trad_visible) or ocr_main_menu:
            arena_pt = MAIN_MENU_ARENA_POINT
            other_pt: Optional[tuple[int, int]] = None
            for txt, _conf, pt in lines:
                ct = _compact(txt)
                if "竞技模式" in ct or "竞技场" in ct:
                    arena_pt = pt
                    break
                if "其他模式" in ct or "其它模式" in ct:
                    other_pt = pt
            return ArenaScreenPerception(
                screen="main_menu",
                draft_phase="LOBBY",
                action_point=arena_pt if ("竞技模式" in joined or menu_trad_visible) else (other_pt or arena_pt),
                raw_lines=raw_texts,
                note="识别到主菜单，准备进入竞技模式",
            )

        # "其他模式" submenu where "竞技模式" is listed
        if ("竞技模式" in joined) and ("选择模式" in joined or "乱斗" in joined or "练习" in joined):
            for txt, _conf, pt in lines:
                if "竞技模式" in _compact(txt):
                    return ArenaScreenPerception(
                        screen="main_menu",
                        draft_phase="LOBBY",
                        action_point=pt,
                        raw_lines=raw_texts,
                        note="识别到模式子菜单中的竞技模式入口",
                    )

        # Match the requested mode itself. The next action needs a fresh frame.
        joined_no_ug = joined.replace("地下竞技场", "").replace("地下竞技模式", "")
        has_normal_label = any(k in joined_no_ug for k in ("普通", "竞技场", "竞技模式"))
        if "地下" in joined and has_normal_label and "选择英雄" not in joined and "30/30" not in joined:
            wanted = "地下" if target_mode == "underground" else "普通"
            wanted_labels = (
                ("地下", "地下竞技场", "地下竞技模式")
                if target_mode == "underground"
                else ("普通", "普通竞技场", "普通竞技模式", "竞技场")
            )
            for text, _, pt in lines:
                ct = _compact(text)
                if ct in wanted_labels and pt[1] < 850:
                    return ArenaScreenPerception(
                        screen="mode_select", draft_phase="LOBBY", action_point=pt,
                        raw_lines=raw_texts, note=f"选择{wanted}竞技场",
                    )

        # 5) Rewards / Run Complete Screen (exclude bare "战利品" so CORE_EX1_096 "战利品贮藏者" never false-triggers!)
        if (
            "选择英雄" not in joined
            and "选一张" not in joined
            and (
                any(k in joined for k in ("点击领取", "完成竞技", "最终奖励", "领取奖励"))
                or (draft_mode_log == "IN_REWARDS" and "领取" in joined)
            )
        ):
            done_pt: Optional[tuple[int, int]] = None
            for txt, _conf, pt in lines:
                if any(k in _compact(txt) for k in ("领取", "完成", "确定", "继续")):
                    done_pt = pt
                    break
            return ArenaScreenPerception(
                screen="rewards",
                draft_phase="REWARDS",
                action_point=done_pt or (960, 860),
                raw_lines=raw_texts,
                note="识别到竞技场奖励结算界面",
            )

        # 6) Underground Post-Loss Redraft Deck Edit (35 cut 5)
        if (
            draft_mode_log == "EDITING_DECK"
            or "编辑套牌" in joined
            or "移除5张" in joined
            or "35/30" in joined
            or ("移除" in joined and "完成" in joined and drafted_count > 30)
        ):
            cat = self.catalog
            deck_candidates: list[DraftCandidate] = []
            finish_pt: Optional[tuple[int, int]] = None
            slot_idx = 0
            for txt, _conf, pt in lines:
                ct = _compact(txt)
                if ct in ("完成", "确认", "确定", "保存") and pt[1] >= 800:
                    finish_pt = pt
                    continue
                if pt[0] >= 1320 and 80 <= pt[1] <= 930 and cat is not None:
                    hit = cat.resolve_arena_card(ct, hero_class=hero_class, pool_ids=pool_ids)
                    if hit is not None:
                        deck_candidates.append(
                            DraftCandidate(
                                slot=slot_idx,
                                card_id=hit.primary_id,
                                name_zh=hit.name,
                                hero_class=hit.card_class,
                                card_type=hit.card_type,
                                cost=hit.cost,
                                click_point=pt,
                            )
                        )
                        slot_idx += 1
            return ArenaScreenPerception(
                screen="redraft_cut",
                draft_phase="REDRAFT_CUT",
                candidates=tuple(deck_candidates),
                action_point=finish_pt,
                raw_lines=raw_texts,
                note=f"识别到战败重选编辑套牌页（可见卡组行 {len(deck_candidates)} 条）",
            )

        # A stale log or the shared ladder Start template alone cannot authorize matchmaking.
        has_ready_evidence = (
            "30/30" in joined
            or ("做好准备" in joined and any(k in joined for k in ("胜场", "查看套牌", "当前奖励等级", "失败")))
            or (
                draft_mode_log == "ACTIVE_DRAFT_DECK"
                and any(k in joined for k in ("胜场", "查看套牌", "当前奖励等级"))
            )
        )
        if (
            has_ready_evidence
            and draft_mode_log != "REDRAFTING"
            and "选择英雄" not in joined
            and "选一张" not in joined
            and "选择一张" not in joined
        ):
            for text, _, pt in lines:
                if _compact(text) in ("开始", "開始", "开始对战", "Play") and pt[1] >= 720 and pt[0] >= 720:
                    return ArenaScreenPerception(
                        screen="ready_up", draft_phase="READY_UP", action_point=pt,
                        raw_lines=raw_texts, note="识别到竞技场备战界面（套牌已就绪，可点击开始对战）",
                    )

        # Visual fallback for hero class (bottom-left portrait banner) & drafted count (bottom-right N/30)
        # so resuming after Ctrl+Q works seamlessly even if Arena.log hasn't flushed or wasn't enabled yet.
        detected_hero_class = ""
        if not hero_class and self.catalog is not None:
            for txt, _conf, (cx, cy) in lines:
                if 360 <= cx <= 740 and 770 <= cy <= 960:
                    cls = self.catalog.resolve_hero_class(txt)
                    if cls:
                        detected_hero_class = cls
                        break
        eff_hero_class = hero_class or detected_hero_class

        detected_drafted_count = 0
        for txt, _conf, (cx, cy) in lines:
            if cx >= 1320 and cy >= 780:
                m_cnt = re.fullmatch(r"(\d{1,2})/30", _compact(txt))
                if m_cnt:
                    detected_drafted_count = int(m_cnt.group(1))
                    break
        eff_drafted_count = max(drafted_count, detected_drafted_count)

        # 8) Hero Pick (3 Heroes)
        if "选择英雄" in joined or (not eff_hero_class and eff_drafted_count == 0):
            hero_cands = self._extract_three_hero_candidates(ref, lines)
            if len(hero_cands) == 3 or ("选择英雄" in joined and len(hero_cands) >= 2):
                return ArenaScreenPerception(
                    screen="hero_pick",
                    draft_phase="HERO_PICK",
                    candidates=tuple(hero_cands),
                    raw_lines=raw_texts,
                    note=f"识别到选英雄界面（{' / '.join(c.name_zh for c in hero_cands)}）",
                )

        # 9) Card Pick / Legendary Package Group Pick (3 Cards)
        card_cands = self._extract_three_card_candidates(
            ref,
            lines,
            hero_class=eff_hero_class,
            drafted_count=eff_drafted_count,
            pool_ids=pool_ids,
            package_lookup=package_lookup,
            allow_repair_pass=True,
            is_draft_hint=is_arena_draft_heading,
        )
        if len(card_cands) == 3:
            is_legendary_group = (
                "传说团队" in joined
                or any(bool(c.package_card_ids) for c in card_cands)
                or (eff_drafted_count == 0 and self._any_legendary(card_cands))
            )
            if draft_mode_log == "REDRAFTING":
                phase: DraftPhase = "REDRAFT_PICK"
                scr = "card_pick"
            elif is_legendary_group:
                phase = "LEGENDARY_PACKAGE_PICK"
                scr = "legendary_pick"
            else:
                phase = "CARD_PICK"
                scr = "card_pick"
            extra_meta: dict[str, Any] = {}
            if detected_hero_class:
                extra_meta["detected_hero_class"] = detected_hero_class
            if detected_drafted_count > 0:
                extra_meta["detected_drafted_count"] = detected_drafted_count
            return ArenaScreenPerception(
                screen=scr,
                draft_phase=phase,
                candidates=tuple(card_cands),
                raw_lines=raw_texts,
                extra=extra_meta,
                note=f"识别到{'传说组合包' if is_legendary_group else '卡牌'}三选一（{' / '.join(c.name_zh for c in card_cands)}）",
            )

        return ArenaScreenPerception(
            screen="unknown",
            raw_lines=raw_texts,
            note=f"暂未匹配明确竞技场阶段（已识别 {len(card_cands)}/3 张候选卡）",
        )

    def _any_legendary(self, cands: list[DraftCandidate]) -> bool:
        cat = self.catalog
        if cat is None:
            return False
        raw_db = cat.raw_cards_dict()
        return any(str((raw_db.get(c.card_id) or {}).get("rarity") or "").upper() == "LEGENDARY" for c in cands)

    def _extract_three_hero_candidates(
        self,
        ref_frame: Any,
        lines: list[tuple[str, float, tuple[int, int]]],
    ) -> list[DraftCandidate]:
        cat = self.catalog
        if cat is None:
            return []
        by_slot: dict[int, DraftCandidate] = {}
        for txt, _conf, (cx, cy) in lines:
            if not (220 <= cy <= 780):
                continue
            slot = _slot_for_x(cx)
            if slot is None or slot in by_slot:
                continue
            cls = cat.resolve_hero_class(txt)
            if cls:
                by_slot[slot] = DraftCandidate(
                    slot=slot,
                    card_id=cls,
                    name_zh=class_label(cls),
                    hero_class=cls,
                    card_type="HERO",
                    click_point=(cx, 365),
                )

        # Targeted 2x upscaled ROI repair for any missing hero banner slot
        if 1 <= len(by_slot) < 3:
            for slot in range(3):
                if slot in by_slot:
                    continue
                x0, x1 = SLOT_COLUMNS[slot]
                sub_lines = self._recognize_roi(ref_frame, (x0, 360, x1, 740), scale=1.8, tag=f"arena_hero_s{slot}")
                for txt, _conf, (scx, _scy) in sub_lines:
                    cls = cat.resolve_hero_class(txt)
                    if cls:
                        by_slot[slot] = DraftCandidate(
                            slot=slot,
                            card_id=cls,
                            name_zh=class_label(cls),
                            hero_class=cls,
                            card_type="HERO",
                            click_point=(scx, 365),
                        )
                        break

        return [by_slot[s] for s in sorted(by_slot)]

    def _extract_three_card_candidates(
        self,
        ref_frame: Any,
        lines: list[tuple[str, float, tuple[int, int]]],
        *,
        hero_class: str,
        pool_ids: Optional[frozenset[str]],
        package_lookup: Optional[Callable[[str], tuple[str, ...]]],
        allow_repair_pass: bool,
        drafted_count: int = 0,
        is_draft_hint: bool = False,
    ) -> list[DraftCandidate]:
        cat = self.catalog
        if cat is None:
            return []

        main_hits: dict[int, tuple[Any, tuple[int, int]]] = {}
        sub_pkg_hits: dict[int, list[str]] = {0: [], 1: [], 2: []}
        slot_body_lines: dict[int, list[tuple[int, int, str]]] = {0: [], 1: [], 2: []}

        for txt, _conf, (cx, cy) in lines:
            slot = _slot_for_x(cx)
            if slot is None:
                continue
            ct = _compact(txt)
            if len(ct) < 2 or ct in ("选择英雄", "竞技模式", "普通", "地下", "确认", "确定", "开始", "构筑套牌"):
                continue
            if 180 <= cy <= 635:
                if 420 <= cy <= 575:
                    slot_body_lines[slot].append((cy, cx, ct))
                if slot in main_hits:
                    continue
                hit = cat.resolve_arena_card(ct, hero_class=hero_class, pool_ids=pool_ids)
                if hit is not None and hit.card_type != "HERO_POWER":
                    click_pt = (cx, max(410, min(555, cy)))
                    main_hits[slot] = (hit, click_pt)
            elif drafted_count == 0 and 635 < cy <= 910:
                hit = cat.resolve_arena_card(ct, hero_class=hero_class, pool_ids=pool_ids)
                if hit is not None and len(sub_pkg_hits[slot]) < 3:
                    sub_pkg_hits[slot].append(hit.primary_id)

        # Pass 1b: match card body description text when curved name ribbons are missed by OCR
        if len(main_hits) < 3 and hasattr(cat, "resolve_arena_card_by_body"):
            for slot in range(3):
                if slot in main_hits:
                    continue
                body_items = sorted(slot_body_lines[slot], key=lambda item: (item[0] // 14, item[1]))
                if not body_items:
                    continue
                body_joined = "".join(item[2] for item in body_items)
                hit = cat.resolve_arena_card_by_body(body_joined, hero_class=hero_class, pool_ids=pool_ids)
                if hit is not None and hit.card_type != "HERO_POWER":
                    avg_x = int(round(sum(item[1] for item in body_items) / len(body_items)))
                    main_hits[slot] = (hit, (avg_x, 425))

        # Pass 2: targeted 2x upscaled ROI repair on any missing slot
        if allow_repair_pass and len(main_hits) < 3 and (len(main_hits) >= 1 or is_draft_hint):
            for slot in range(3):
                if slot in main_hits:
                    continue
                x0, x1 = SLOT_COLUMNS[slot]
                sub_lines = self._recognize_roi(ref_frame, (x0 + 10, 260, x1 - 10, 620), scale=2.0, tag=f"arena_card_s{slot}")
                sub_bodies: list[tuple[int, int, str]] = []
                for txt, _conf, (cx, cy) in sub_lines:
                    ct = _compact(txt)
                    if len(ct) < 2:
                        continue
                    if 420 <= cy <= 575:
                        sub_bodies.append((cy, cx, ct))
                    hit = cat.resolve_arena_card(ct, hero_class=hero_class, pool_ids=pool_ids)
                    if hit is not None and hit.card_type != "HERO_POWER":
                        main_hits[slot] = (hit, (cx, max(410, min(555, cy))))
                        break
                if slot not in main_hits and sub_bodies and hasattr(cat, "resolve_arena_card_by_body"):
                    sub_bodies.sort(key=lambda item: (item[0] // 14, item[1]))
                    hit = cat.resolve_arena_card_by_body(
                        "".join(item[2] for item in sub_bodies),
                        hero_class=hero_class,
                        pool_ids=pool_ids,
                    )
                    if hit is not None and hit.card_type != "HERO_POWER":
                        avg_x = int(round(sum(item[1] for item in sub_bodies) / len(sub_bodies)))
                        main_hits[slot] = (hit, (avg_x, 425))

        raw_db = cat.raw_cards_dict()
        result: list[DraftCandidate] = []
        for slot in sorted(main_hits):
            hit, click_pt = main_hits[slot]
            is_leg = str((raw_db.get(hit.primary_id) or {}).get("rarity") or "").upper() == "LEGENDARY"
            pkg_ids: tuple[str, ...] = ()
            if drafted_count == 0 and package_lookup is not None:
                for cand_cid in hit.ids:
                    looked = package_lookup(cand_cid)
                    if looked:
                        pkg_ids = tuple(looked)
                        break
            if drafted_count == 0 and is_leg and not pkg_ids and sub_pkg_hits[slot]:
                pkg_ids = tuple(sub_pkg_hits[slot][:3])
            pkg_names = tuple(
                str((raw_db.get(pid) or {}).get("name") or pid)
                for pid in pkg_ids
            )
            result.append(
                DraftCandidate(
                    slot=slot,
                    card_id=hit.primary_id,
                    name_zh=hit.name,
                    hero_class=hit.card_class,
                    card_type=hit.card_type,
                    cost=hit.cost,
                    package_card_ids=pkg_ids,
                    package_names_zh=pkg_names,
                    click_point=click_pt,
                )
            )
        return result
