"""Statistical + bounded deck-synergy Arena drafting engine (`PublicArenaDraftStrategy`).

Covers all modern Hearthstone Arena phases across Normal & Underground modes:
1. `HERO_PICK`: 3-hero class tier ranking from live games-weighted public stats
2. `LEGENDARY_PACKAGE_PICK`: 1st-pick Legendary + 3-card package group evaluation (`BestCardTilt`)
3. `CARD_PICK` & `REDRAFT_PICK`: Bayesian shrunk `drawn_win_rate` + offline metadata backstop
   + bounded minions-only mana curve fit, weapon/location crowding, and dead-payoff guard
4. `REDRAFT_CUT`: Underground post-loss 35-cut-5 marginal deck evaluation
"""

from __future__ import annotations

import json
import math
import os
import re
import unicodedata
from pathlib import Path
from typing import Any, Optional

from hshelm_protocol import (
    ArenaDraftProvider,
    DraftCandidate,
    DraftCandidateEval,
    DraftDecision,
    DraftObservation,
)

from ..paths import resolve_project_root, resolve_runtime_root
from .hsreplay_feed import (
    ARENA_CLASSES,
    CLASS_ZH_LABELS,
    ArenaStatsSnapshot,
    CardArenaStat,
    HsReplayArenaStatsFeed,
    default_arena_stats_feed,
)

# Target minion distribution over a 30-card Arena deck, differentiated by class tempo archetype.
_TARGET_MINION_CURVE_SHARES: dict[int, float] = {
    1: 0.10,
    2: 0.24,
    3: 0.23,
    4: 0.19,
    5: 0.12,
    6: 0.12,  # 6+ bucket
}
_EXPECTED_TOTAL_MINIONS = 19.0
_TEMPO_CURVE_SHARES: dict[int, float] = {
    1: 0.14,
    2: 0.28,
    3: 0.24,
    4: 0.16,
    5: 0.10,
    6: 0.08,
}
_CONTROL_CURVE_SHARES: dict[int, float] = {
    1: 0.08,
    2: 0.21,
    3: 0.22,
    4: 0.19,
    5: 0.14,
    6: 0.16,
}
# (curve_shares, expected_minions, min_minion_ratio_floor)
_CLASS_CURVE_PROFILES: dict[str, tuple[dict[int, float], float, float]] = {
    "HUNTER": (_TEMPO_CURVE_SHARES, 20.0, 0.50),
    "DEMONHUNTER": (_TEMPO_CURVE_SHARES, 19.5, 0.48),
    "ROGUE": (_TEMPO_CURVE_SHARES, 19.5, 0.48),
    "MAGE": (_CONTROL_CURVE_SHARES, 17.5, 0.42),
    "PRIEST": (_CONTROL_CURVE_SHARES, 17.5, 0.42),
    "WARRIOR": (_CONTROL_CURVE_SHARES, 18.0, 0.44),
    "WARLOCK": (_CONTROL_CURVE_SHARES, 18.0, 0.44),
}
_DEFAULT_CURVE_PROFILE: tuple[dict[int, float], float, float] = (
    _TARGET_MINION_CURVE_SHARES,
    _EXPECTED_TOTAL_MINIONS,
    0.46,
)
_MAX_CURVE_BONUS = 4.0
_MAX_CURVE_PENALTY = 4.2
_MAX_SYNERGY_BONUS = 5.5
_MAX_DEAD_CARD_PENALTY = 7.5
_MAX_COMBINED_BONUS = 6.5
_MAX_COMBINED_PENALTY = 8.5

# Offline fallback class order when completely offline with zero cached stats
_OFFLINE_CLASS_PRIOR_SCORE: dict[str, float] = {
    "DEATHKNIGHT": 64.0,
    "MAGE": 56.0,
    "PALADIN": 55.0,
    "SHAMAN": 54.0,
    "ROGUE": 53.0,
    "WARLOCK": 53.0,
    "HUNTER": 52.0,
    "WARRIOR": 51.0,
    "PRIEST": 49.0,
    "DRUID": 48.0,
    "DEMONHUNTER": 46.0,
}

_TRIBE_ZH_KEYWORDS: dict[str, tuple[str, ...]] = {
    "DRAGON": ("龙",),
    "MECHANICAL": ("机械",),
    "ELEMENTAL": ("元素",),
    "BEAST": ("野兽",),
    "DEMON": ("恶魔",),
    "PIRATE": ("海盗",),
    "MURLOC": ("鱼人",),
    "UNDEAD": ("亡灵",),
    "NAGA": ("纳迦",),
    "TOTEM": ("图腾",),
    "DRAENEI": ("德莱尼",),
}

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_CONDITIONAL_DEPENDENCY_RE = re.compile(
    r"(如果你(?:控制|的手牌中有|在上一回合使用过)|若你(?:控制|手牌中有)|每有一个友方)"
)
_SELF_GENERATION_RE = re.compile(r"(召唤|随机获取|发现一张|置入你的手牌)")


def _norm_name(text: Any) -> str:
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", str(text)).lower()
    return "".join(ch for ch in s if ch.isalnum())


def _clean_card_text(raw: Any) -> str:
    if not raw:
        return ""
    no_tags = _HTML_TAG_RE.sub("", str(raw))
    return _WHITESPACE_RE.sub(" ", no_tags).strip()


def _normalize_race(raw_race: Any) -> str:
    ru = str(raw_race or "").strip().upper()
    if ru == "MECH":
        return "MECHANICAL"
    return ru


def _curve_bucket(cost: int) -> int:
    if cost <= 1:
        return 1
    if cost >= 6:
        return 6
    return cost


def _discover_default_cards_by_id() -> dict[str, dict[str, Any]]:
    env_cards = os.environ.get("HSHELM_CARDS_JSON", "").strip()
    proj_root = resolve_project_root()
    candidates: list[Path] = []
    if env_cards:
        candidates.append(Path(env_cards).expanduser())
    candidates.append(resolve_runtime_root() / "cards.json")
    candidates.append(proj_root / "cards.json")
    pkg_dir = proj_root / "packages"
    if pkg_dir.is_dir():
        candidates.extend(sorted(pkg_dir.glob("*/src/*/assets/cards.json")))
    for path in candidates:
        try:
            if path.is_file():
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    return {
                        str(item["id"]): item
                        for item in raw
                        if isinstance(item, dict) and item.get("id")
                    }
        except Exception:
            continue
    return {}


class PublicArenaDraftStrategy(ArenaDraftProvider):
    """Cross-platform Arena draft provider backed by public HSReplay stats + `cards.json` metadata."""

    provider_id = "hsreplay_public"

    def __init__(
        self,
        *,
        feed: Optional[HsReplayArenaStatsFeed] = None,
        cards_by_id: Optional[dict[str, dict[str, Any]]] = None,
        allow_network: bool = True,
    ) -> None:
        self.feed = feed if feed is not None else default_arena_stats_feed()
        self._cards_by_id = cards_by_id
        self._allow_network = bool(allow_network)
        self._reprint_groups: Optional[dict[str, tuple[str, ...]]] = None

    @property
    def cards_by_id(self) -> dict[str, dict[str, Any]]:
        if self._cards_by_id is None:
            self._cards_by_id = _discover_default_cards_by_id()
        return self._cards_by_id

    def _ensure_reprint_groups(self) -> dict[str, tuple[str, ...]]:
        if self._reprint_groups is not None:
            return self._reprint_groups
        by_identity: dict[tuple[str, str, str], list[str]] = {}
        for cid, card in self.cards_by_id.items():
            if not card.get("collectible"):
                continue
            key = (
                _norm_name(card.get("name")),
                str(card.get("cardClass") or "NEUTRAL").upper(),
                str(card.get("type") or "").upper(),
            )
            if key[0]:
                by_identity.setdefault(key, []).append(cid)
        mapping: dict[str, tuple[str, ...]] = {}
        for group in by_identity.values():
            tup = tuple(group)
            for cid in tup:
                mapping[cid] = tup
        self._reprint_groups = mapping
        return mapping

    def card_name_zh(self, card_id: str) -> str:
        cid = str(card_id or "").strip().upper()
        if cid in CLASS_ZH_LABELS:
            return CLASS_ZH_LABELS[cid]
        card = self.cards_by_id.get(card_id) or self.cards_by_id.get(cid)
        if card and card.get("name"):
            return str(card["name"]).strip()
        return card_id

    # --------------------------------------------------------- Offline Heuristic Backstop
    def heuristic_base_score(self, card_id: str) -> float:
        """Compute an offline 0-100 metadata score from `cards.json` when empirical stats are absent."""
        card = self.cards_by_id.get(card_id)
        if not card:
            return 48.0
        ctype = str(card.get("type") or "MINION").upper()
        cost = max(0, int(card.get("cost") or 0))
        atk = int(card.get("attack") or 0)
        hp = int(card.get("health") or card.get("durability") or 0)
        rarity = str(card.get("rarity") or "").upper()
        mechs = {str(m).upper() for m in (card.get("mechanics") or ())}
        text = _clean_card_text(card.get("text"))

        score = 48.5
        if ctype == "MINION":
            vanilla = 2 * cost + 1
            stat_diff = (atk + hp) - vanilla
            score += max(-8.0, min(8.0, stat_diff * 2.1))
            if cost in (2, 3, 4) and hp >= cost:
                score += 1.5
            if hp == 1 and cost >= 2 and "DIVINE_SHIELD" not in mechs and "REBORN" not in mechs:
                score -= 2.5
        elif ctype == "WEAPON":
            score += 4.5 + min(6.0, (atk * max(1, hp) - cost * 1.6) * 1.2)
        elif ctype == "SPELL":
            score += 1.5
            if "造成" in text and "伤害" in text:
                score += 3.2
            if "消灭" in text:
                score += 3.8
            if "所有敌方" in text or "所有随从" in text:
                score += 3.5
        elif ctype == "LOCATION":
            score += 2.2
        elif ctype == "HERO":
            score += 9.5

        keyword_bonuses = {
            "DISCOVER": 3.4,
            "RUSH": 3.2,
            "CHARGE": 3.5,
            "DIVINE_SHIELD": 2.8,
            "REBORN": 2.4,
            "POISONOUS": 2.6,
            "TAUNT": 1.6,
            "LIFESTEAL": 1.8,
            "BATTLECRY": 1.2,
            "DEATHRATTLE": 1.1,
            "WINDFURY": 1.4,
            "TRADEABLE": 1.2,
        }
        for kw, bonus in keyword_bonuses.items():
            if kw in mechs:
                score += bonus
        if "发现" in text and "DISCOVER" not in mechs:
            score += 2.8
        if "抽" in text and "牌" in text:
            score += 1.6
        if rarity == "LEGENDARY":
            score += 2.2
        if cost >= 8:
            score -= (cost - 7) * 1.1

        # Model-only shrink toward 50 so unmeasured cards stay conservative
        shrunk = 50.0 + 0.62 * (score - 50.0)
        return max(20.0, min(82.0, shrunk))

    # --------------------------------------------------------- Empirical Stat Lookup
    def _lookup_card_stats(
        self,
        snap: Optional[ArenaStatsSnapshot],
        card_id: str,
        hero_class: str,
    ) -> tuple[Optional[CardArenaStat], Optional[CardArenaStat], str]:
        """Return `(class_stat, all_stat, resolved_pool_card_id)`, checking all equivalent reprints in class pool first."""
        if snap is None or not snap.pool_card_ids or not card_id:
            return None, None, card_id
        cls_key = str(hero_class or "").strip().upper()
        cls_bucket = snap.per_class.get(cls_key) or {}

        candidates = [card_id]
        for alt_id in self._ensure_reprint_groups().get(card_id, ()):
            if alt_id not in candidates:
                candidates.append(alt_id)

        best_cls_id: Optional[str] = None
        best_cls_st: Optional[CardArenaStat] = None
        for cid in candidates:
            st = cls_bucket.get(cid)
            if st is not None and (best_cls_st is None or st.num_games > best_cls_st.num_games):
                best_cls_st = st
                best_cls_id = cid

        best_all_id: Optional[str] = None
        best_all_st: Optional[CardArenaStat] = None
        if best_cls_id and best_cls_id in snap.all_cards:
            best_all_st = snap.all_cards[best_cls_id]
            best_all_id = best_cls_id
        else:
            for cid in candidates:
                st = snap.all_cards.get(cid)
                if st is not None and (best_all_st is None or st.num_games > best_all_st.num_games):
                    best_all_st = st
                    best_all_id = cid

        resolved = best_cls_id or best_all_id or card_id
        return best_cls_st, best_all_st, resolved

    def score_single_card_base(
        self,
        card_id: str,
        hero_class: str,
        snap: Optional[ArenaStatsSnapshot],
    ) -> tuple[float, Optional[float], Optional[float], int, bool, str]:
        """Return `(base_score_0_100, drawn_wr, deck_wr, num_games, from_public, resolved_id)`."""
        heur = self.heuristic_base_score(card_id)
        cls_st, all_st, resolved_id = self._lookup_card_stats(snap, card_id, hero_class)
        has_cls = cls_st is not None and cls_st.num_games > 0
        has_all = all_st is not None and all_st.num_games > 0
        if snap is None or not snap.pool_card_ids or (not has_cls and not has_all):
            # Even if num_games == 0 was reported in an anomalous row, fall back safely without AssertionError
            fallback_st = cls_st or all_st
            if snap is not None and snap.pool_card_ids and fallback_st is not None:
                pool_med = snap.pool_median_drawn_wr
                pool_sig = max(0.5, snap.pool_sigma_drawn_wr)
                emp_score = 50.0 + 36.0 * math.tanh((fallback_st.drawn_win_rate - pool_med) / (2.15 * pool_sig))
                blended = 0.35 * emp_score + 0.65 * heur
                return max(5.0, min(98.0, blended)), fallback_st.drawn_win_rate, fallback_st.win_rate, 0, True, resolved_id
            return heur, None, None, 0, False, resolved_id

        pool_med = snap.pool_median_drawn_wr
        pool_sig = max(0.5, snap.pool_sigma_drawn_wr)

        if all_st is not None and all_st.num_games > 0:
            all_prior_wr = (
                all_st.num_games * all_st.drawn_win_rate + 250.0 * pool_med
            ) / (all_st.num_games + 250.0)
        else:
            all_prior_wr = pool_med

        if has_cls and cls_st is not None:
            n = cls_st.num_games
            raw_drawn = cls_st.drawn_win_rate
            raw_deck = cls_st.win_rate
            shrunk_wr = (n * raw_drawn + 320.0 * all_prior_wr) / (n + 320.0)
        elif all_st is not None:
            n = all_st.num_games
            raw_drawn = all_st.drawn_win_rate
            raw_deck = all_st.win_rate
            shrunk_wr = all_prior_wr
        else:
            return heur, None, None, 0, False, resolved_id

        emp_score = 50.0 + 36.0 * math.tanh((shrunk_wr - pool_med) / (2.15 * pool_sig))
        # Weight empirical stats 2:1 over heuristic, scaled by sample confidence n / (n + 180)
        emp_weight = 1.0 * (n / (n + 180.0))
        heur_weight = 0.35 * (180.0 / (n + 180.0))
        blended = (emp_weight * emp_score + heur_weight * heur) / max(1e-6, emp_weight + heur_weight)
        return max(5.0, min(98.0, blended)), raw_drawn, raw_deck, n, True, resolved_id

    # --------------------------------------------------------- Synergy & Curve Fit
    def compute_deck_fit_breakdown(
        self,
        card_id: str,
        drafted_card_ids: tuple[str, ...],
        *,
        hero_class: str = "",
        pick_index: int = 1,
        total_picks: int = 30,
    ) -> tuple[float, float, list[str]]:
        """Compute bounded `(curve_delta, synergy_delta, reason_tags)` from class curve, minion ratio, crowding, and synergies."""
        del pick_index
        card = self.cards_by_id.get(card_id)
        if not card:
            return 0.0, 0.0, []

        drafted_n = len(drafted_card_ids)
        progress = min(1.0, max(0.0, float(drafted_n) / max(1.0, float(total_picks - 4))))
        ctype = str(card.get("type") or "").upper()
        cost = max(0, int(card.get("cost") or 0))
        races = {_normalize_race(r) for r in (card.get("races") or ([card["race"]] if card.get("race") else [])) if _normalize_race(r)}
        school = str(card.get("spellSchool") or "").upper()
        mechs = {str(m).upper() for m in (card.get("mechanics") or ())}
        text = _clean_card_text(card.get("text"))

        cls_key = str(hero_class or "").strip().upper()
        curve_shares, expected_minions, min_minion_floor = _CLASS_CURVE_PROFILES.get(
            cls_key, _DEFAULT_CURVE_PROFILE
        )

        # Summarize drafted deck
        minion_buckets = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0}
        minion_total = 0
        weapon_count = 0
        location_count = 0
        secret_count = 0
        tribe_counts: dict[str, int] = {}
        school_counts: dict[str, int] = {}

        for d_cid in drafted_card_ids:
            dc = self.cards_by_id.get(d_cid)
            if not dc:
                continue
            d_type = str(dc.get("type") or "").upper()
            d_cost = max(0, int(dc.get("cost") or 0))
            if d_type == "MINION":
                minion_total += 1
                minion_buckets[_curve_bucket(d_cost)] += 1
            elif d_type == "WEAPON":
                weapon_count += 1
            elif d_type == "LOCATION":
                location_count += 1
            d_mechs = {str(m).upper() for m in (dc.get("mechanics") or ())}
            if "SECRET" in d_mechs:
                secret_count += 1
            for r in (dc.get("races") or ([dc["race"]] if dc.get("race") else [])):
                ru = _normalize_race(r)
                if ru == "ALL":
                    for k_tr in _TRIBE_ZH_KEYWORDS:
                        tribe_counts[k_tr] = tribe_counts.get(k_tr, 0) + 1
                elif ru:
                    tribe_counts[ru] = tribe_counts.get(ru, 0) + 1
            d_sch = str(dc.get("spellSchool") or "").upper()
            if d_sch:
                school_counts[d_sch] = school_counts.get(d_sch, 0) + 1

        curve_delta = 0.0
        synergy_delta = 0.0
        notes: list[str] = []

        # 1) Class-aware Minions-only Mana Curve Fit (ramps up right after 1+3 legendary package at 4/30)
        if ctype == "MINION" and drafted_n >= 4:
            b = _curve_bucket(cost)
            expected_so_far = expected_minions * (drafted_n / 30.0) * curve_shares[b]
            actual = float(minion_buckets[b])
            gap = expected_so_far - actual
            curve_weight = 0.25 + 0.75 * progress
            if gap >= 0.75 and b in (1, 2, 3, 4):
                cap_bonus = 3.2 if b in (2, 3, 4) else 1.6
                adj = min(cap_bonus, gap * 1.25 * curve_weight)
                curve_delta += adj
                notes.append(f"补{b}费曲线(+{adj:.1f})")
            elif gap <= -1.05:
                cap_pen = 3.6 if b == 6 else 2.2
                adj = max(-cap_pen, gap * 1.05 * curve_weight)
                curve_delta += adj
                notes.append(f"{'高费' if b == 6 else str(b) + '费'}曲线饱和({adj:.1f})")

        # 1b) Spell / Minion ratio guard (prevent drafting 18+ spells with no board)
        if drafted_n >= 10:
            minion_ratio = minion_total / float(drafted_n)
            if minion_ratio < min_minion_floor:
                deficit = min_minion_floor - minion_ratio
                ratio_scale = 0.45 + 0.55 * progress
                if ctype == "MINION" and cost <= 5:
                    boost = min(2.0, (0.7 + deficit * 5.5) * ratio_scale)
                    curve_delta += boost
                    notes.append(f"补随从占比(+{boost:.1f})")
                elif ctype == "SPELL" and minion_ratio < (min_minion_floor - 0.04):
                    pen = -min(2.0, (0.65 + deficit * 5.0) * ratio_scale)
                    curve_delta += pen
                    notes.append(f"法术偏多缺随从({pen:.1f})")

        # 2) Weapon & Location Crowding
        if ctype == "WEAPON" and weapon_count >= 2:
            pen = -min(4.5, 1.8 * (weapon_count - 1))
            synergy_delta += pen
            notes.append(f"已有{weapon_count}把武器({pen:.1f})")
        elif ctype == "LOCATION" and location_count >= 2:
            pen = -min(2.4, 0.9 * (location_count - 1))
            synergy_delta += pen
            notes.append(f"地标拥挤({pen:.1f})")

        # 3) Tribe / Spell School / Secret Synergy & Dead-Payoff Penalty
        for r in races:
            if r != "ALL" and tribe_counts.get(r, 0) >= 3:
                bonus = min(1.8, 0.45 * tribe_counts[r])
                synergy_delta += bonus
                notes.append(f"契合已选{_TRIBE_ZH_KEYWORDS.get(r, (r,))[0]}体系(+{bonus:.1f})")
                break
        if school and school_counts.get(school, 0) >= 3:
            synergy_delta += 0.9
            notes.append("法术派系协同(+0.9)")

        dead_penalty = 0.0
        if text and _CONDITIONAL_DEPENDENCY_RE.search(text) and not _SELF_GENERATION_RE.search(text):
            for tribe_enum, zh_words in _TRIBE_ZH_KEYWORDS.items():
                if any(w in text for w in zh_words) and tribe_enum not in races:
                    cnt = tribe_counts.get(tribe_enum, 0)
                    if cnt == 0 and progress >= 0.35:
                        dead_penalty = -min(_MAX_DEAD_CARD_PENALTY, 2.2 + 5.0 * progress)
                        notes.append(f"缺{zh_words[0]}底座({dead_penalty:.1f})")
                    elif cnt >= 3:
                        bonus = min(2.4, 0.65 * cnt)
                        synergy_delta += bonus
                        notes.append(f"{zh_words[0]}配合(+{bonus:.1f})")
                    break
            if "奥秘" in text and "SECRET" not in mechs:
                if secret_count == 0 and progress >= 0.35:
                    dead_penalty = min(dead_penalty, -min(6.0, 2.0 + 4.0 * progress))
                    notes.append(f"无奥秘配合({dead_penalty:.1f})")
                elif secret_count >= 1:
                    synergy_delta += 1.6
                    notes.append("奥秘配合(+1.6)")

        clamped_curve = max(-_MAX_CURVE_PENALTY, min(_MAX_CURVE_BONUS, curve_delta))
        clamped_syn = max(-_MAX_DEAD_CARD_PENALTY, min(_MAX_SYNERGY_BONUS, max(-_MAX_SYNERGY_BONUS, min(_MAX_SYNERGY_BONUS, synergy_delta)) + dead_penalty))
        combined = clamped_curve + clamped_syn
        if combined > _MAX_COMBINED_BONUS:
            overflow = combined - _MAX_COMBINED_BONUS
            clamped_syn = max(0.0, clamped_syn - overflow)
            if clamped_curve + clamped_syn > _MAX_COMBINED_BONUS:
                clamped_curve = _MAX_COMBINED_BONUS - clamped_syn
        elif combined < -_MAX_COMBINED_PENALTY:
            underflow = -_MAX_COMBINED_PENALTY - combined
            clamped_curve = min(0.0, clamped_curve + underflow)
            if clamped_curve + clamped_syn < -_MAX_COMBINED_PENALTY:
                clamped_syn = -_MAX_COMBINED_PENALTY - clamped_curve
        return round(clamped_curve, 2), round(clamped_syn, 2), notes

    def compute_deck_synergy_delta(
        self,
        card_id: str,
        drafted_card_ids: tuple[str, ...],
        *,
        hero_class: str = "",
        pick_index: int = 1,
        total_picks: int = 30,
    ) -> tuple[float, list[str]]:
        """Compute combined bounded `(delta_points, reason_tags)` (curve + synergy)."""
        curve_delta, synergy_delta, notes = self.compute_deck_fit_breakdown(
            card_id,
            drafted_card_ids,
            hero_class=hero_class,
            pick_index=pick_index,
            total_picks=total_picks,
        )
        return round(curve_delta + synergy_delta, 2), notes

    # --------------------------------------------------------- Phase Dispatch
    def decide_draft(self, obs: DraftObservation) -> DraftDecision:
        snap = self.feed.snapshot(allow_network=self._allow_network)
        if obs.phase == "HERO_PICK":
            return self._decide_hero(obs, snap)
        if obs.phase == "REDRAFT_CUT":
            return self._decide_redraft_cut(obs, snap)
        if obs.phase == "LEGENDARY_PACKAGE_PICK":
            return self._decide_legendary_package(obs, snap)
        return self._decide_card_pick(obs, snap)

    def _decide_hero(
        self,
        obs: DraftObservation,
        snap: Optional[ArenaStatsSnapshot],
    ) -> DraftDecision:
        evals: list[DraftCandidateEval] = []
        for cand in obs.candidates:
            cls = str(cand.hero_class or cand.card_id or "").strip().upper()
            if cls not in ARENA_CLASSES and cand.card_id in self.cards_by_id:
                cls = str(self.cards_by_id[cand.card_id].get("cardClass") or "").upper()
            zh = cand.name_zh or CLASS_ZH_LABELS.get(cls, cls or f"英雄{cand.slot + 1}")
            tier = snap.class_tiers.get(cls) if snap else None
            if tier is not None and tier.sample_games > 0:
                score = tier.score_100
                wr = tier.win_rate
                rank_val: Optional[int] = tier.rank
                fit_tags: tuple[str, ...] = (f"职业排名 #{tier.rank}/11",)
                reason = f"{tier.name_zh}当季胜率 {tier.win_rate:.1f}%（第 {tier.rank}/11 位）"
                from_pub = True
                games = tier.sample_games
            else:
                score = _OFFLINE_CLASS_PRIOR_SCORE.get(cls, 50.0)
                wr = None
                rank_val = None
                fit_tags = ("离线职业先验",)
                reason = f"{zh}（离线职业先验评分）"
                from_pub = False
                games = 0
            evals.append(
                DraftCandidateEval(
                    slot=cand.slot,
                    card_id=cls or cand.card_id,
                    name_zh=zh,
                    total_score=score,
                    base_score=score,
                    synergy_delta=0.0,
                    drawn_win_rate=wr,
                    deck_win_rate=wr,
                    num_games=games,
                    from_public_stats=from_pub,
                    fit_notes=fit_tags,
                    class_rank=rank_val,
                    reason=reason,
                )
            )

        if not evals:
            return DraftDecision(
                phase="HERO_PICK",
                chosen_slot=0,
                reason="未检测到候选英雄",
                provider_id=self.provider_id,
            )
        best = max(evals, key=lambda e: (e.total_score, -e.slot))
        return DraftDecision(
            phase="HERO_PICK",
            chosen_slot=best.slot,
            chosen_card_id=best.card_id,
            chosen_name_zh=best.name_zh,
            score=best.total_score,
            reason=best.reason,
            evaluations=tuple(evals),
            provider_id=self.provider_id,
        )

    def _decide_legendary_package(
        self,
        obs: DraftObservation,
        snap: Optional[ArenaStatsSnapshot],
    ) -> DraftDecision:
        evals: list[DraftCandidateEval] = []
        for cand in obs.candidates:
            base, drawn_wr, deck_wr, games, from_pub, resolved_id = self.score_single_card_base(
                cand.card_id, obs.hero_class, snap
            )
            pkg_ids = cand.package_card_ids
            if not pkg_ids and snap is not None:
                pkg_ids = snap.legendary_packages.get(resolved_id) or snap.legendary_packages.get(cand.card_id, ())
            pkg_names = cand.package_names_zh or tuple(self.card_name_zh(pid) for pid in pkg_ids)

            group_cards = [resolved_id or cand.card_id, *pkg_ids]
            member_scores: list[float] = []
            for idx, m_cid in enumerate(group_cards):
                m_base, *_ = self.score_single_card_base(m_cid, obs.hero_class, snap)
                other_in_group = tuple(c for j, c in enumerate(group_cards) if j != idx)
                m_curve, m_syn, _ = self.compute_deck_fit_breakdown(
                    m_cid,
                    obs.drafted_card_ids + other_in_group,
                    hero_class=obs.hero_class,
                    pick_index=obs.pick_index,
                    total_picks=obs.total_picks,
                )
                member_scores.append(m_base + m_curve + m_syn)

            mean_sc = sum(member_scores) / len(member_scores)
            best_sc = max(member_scores)
            # BestCardTilt: 1st pick is the run's guaranteed bomb opportunity
            group_total = mean_sc + 0.35 * (best_sc - mean_sc)
            syn_delta = group_total - base
            zh_name = cand.name_zh or self.card_name_zh(resolved_id or cand.card_id)
            pkg_desc = f" + 组合[{'/'.join(pkg_names)}]" if pkg_names else ""
            wr_desc = f"抽到胜率 {drawn_wr:.1f}%" if drawn_wr is not None else "离线元数据评估"
            pkg_fit_notes: list[str] = []
            if pkg_names:
                pkg_fit_notes.append(f"组合包加权({syn_delta:+.1f})")
            evals.append(
                DraftCandidateEval(
                    slot=cand.slot,
                    card_id=resolved_id or cand.card_id,
                    name_zh=zh_name,
                    total_score=group_total,
                    base_score=base,
                    synergy_delta=syn_delta,
                    drawn_win_rate=drawn_wr,
                    deck_win_rate=deck_wr,
                    num_games=games,
                    from_public_stats=from_pub,
                    package_card_ids=tuple(pkg_ids),
                    package_names_zh=tuple(pkg_names),
                    fit_notes=tuple(pkg_fit_notes),
                    reason=f"{zh_name}{pkg_desc}（{wr_desc}）",
                )
            )

        if not evals:
            return DraftDecision(
                phase="LEGENDARY_PACKAGE_PICK",
                chosen_slot=0,
                reason="未检测到候选传说组合包",
                provider_id=self.provider_id,
            )
        best = max(evals, key=lambda e: (e.total_score, -e.slot))
        return DraftDecision(
            phase="LEGENDARY_PACKAGE_PICK",
            chosen_slot=best.slot,
            chosen_card_id=best.card_id,
            chosen_name_zh=best.name_zh,
            score=best.total_score,
            reason=best.reason,
            evaluations=tuple(evals),
            provider_id=self.provider_id,
        )

    def _decide_card_pick(
        self,
        obs: DraftObservation,
        snap: Optional[ArenaStatsSnapshot],
    ) -> DraftDecision:
        evals: list[DraftCandidateEval] = []
        for cand in obs.candidates:
            base, drawn_wr, deck_wr, games, from_pub, resolved_id = self.score_single_card_base(
                cand.card_id, obs.hero_class, snap
            )
            eff_id = resolved_id or cand.card_id
            curve_delta, syn_delta, fit_notes = self.compute_deck_fit_breakdown(
                eff_id,
                obs.drafted_card_ids,
                hero_class=obs.hero_class,
                pick_index=obs.pick_index,
                total_picks=obs.total_picks,
            )
            total = max(1.0, min(99.5, base + curve_delta + syn_delta))
            zh_name = cand.name_zh or self.card_name_zh(eff_id)
            parts: list[str] = []
            if drawn_wr is not None:
                parts.append(f"抽到胜率 {drawn_wr:.1f}% ({games}场)")
            else:
                parts.append("离线元数据评分")
            if fit_notes:
                parts.extend(fit_notes)
            evals.append(
                DraftCandidateEval(
                    slot=cand.slot,
                    card_id=eff_id,
                    name_zh=zh_name,
                    total_score=total,
                    base_score=base,
                    curve_delta=curve_delta,
                    synergy_delta=syn_delta,
                    drawn_win_rate=drawn_wr,
                    deck_win_rate=deck_wr,
                    num_games=games,
                    from_public_stats=from_pub,
                    fit_notes=tuple(fit_notes),
                    reason=" · ".join(parts),
                )
            )

        if not evals:
            return DraftDecision(
                phase=obs.phase,
                chosen_slot=0,
                reason="未检测到候选卡牌",
                provider_id=self.provider_id,
            )
        best = max(evals, key=lambda e: (e.total_score, -e.slot))
        return DraftDecision(
            phase=obs.phase,
            chosen_slot=best.slot,
            chosen_card_id=best.card_id,
            chosen_name_zh=best.name_zh,
            score=best.total_score,
            reason=f"{best.name_zh}（综合 {best.total_score:.1f} 分：{best.reason}）",
            evaluations=tuple(evals),
            provider_id=self.provider_id,
        )

    def _decide_redraft_cut(
        self,
        obs: DraftObservation,
        snap: Optional[ArenaStatsSnapshot],
    ) -> DraftDecision:
        """Rank the post-loss deck ascending so the weakest cards are cut first."""
        cuts_needed = max(1, int(obs.redraft_cuts_remaining or 5))
        deck = list(obs.drafted_card_ids)
        scored_deck: list[tuple[float, int, str]] = []
        for idx, cid in enumerate(deck):
            rest = tuple(deck[:idx] + deck[idx + 1 :])
            base, *_ = self.score_single_card_base(cid, obs.hero_class, snap)
            curve_d, syn_d, _ = self.compute_deck_fit_breakdown(
                cid, rest, hero_class=obs.hero_class, pick_index=30, total_picks=30
            )
            scored_deck.append((base + curve_d + syn_d, idx, cid))
        scored_deck.sort(key=lambda item: (item[0], item[2]))
        recommended_cuts = tuple(item[2] for item in scored_deck[:cuts_needed])

        evals: list[DraftCandidateEval] = []
        if obs.candidates:
            for cand in obs.candidates:
                base, drawn_wr, deck_wr, games, from_pub, resolved_id = self.score_single_card_base(
                    cand.card_id, obs.hero_class, snap
                )
                eff_id = resolved_id or cand.card_id
                rest = list(deck)
                if eff_id in rest:
                    rest.remove(eff_id)
                curve_d, syn_d, notes = self.compute_deck_fit_breakdown(
                    eff_id, tuple(rest), hero_class=obs.hero_class, pick_index=30, total_picks=30
                )
                tot = base + curve_d + syn_d
                evals.append(
                    DraftCandidateEval(
                        slot=cand.slot,
                        card_id=eff_id,
                        name_zh=cand.name_zh or self.card_name_zh(eff_id),
                        total_score=tot,
                        base_score=base,
                        curve_delta=curve_d,
                        synergy_delta=syn_d,
                        drawn_win_rate=drawn_wr,
                        deck_win_rate=deck_wr,
                        num_games=games,
                        from_public_stats=from_pub,
                        reason=" · ".join(notes) if notes else "低边际贡献待剔除",
                    )
                )
            weakest = min(evals, key=lambda e: (e.total_score, e.slot))
            return DraftDecision(
                phase="REDRAFT_CUT",
                chosen_slot=weakest.slot,
                chosen_card_id=weakest.card_id,
                chosen_name_zh=weakest.name_zh,
                score=weakest.total_score,
                reason=f"建议剔除「{weakest.name_zh}」（全套牌最低边际分 {weakest.total_score:.1f}）",
                evaluations=tuple(evals),
                cut_card_ids=recommended_cuts,
                provider_id=self.provider_id,
            )

        first_cut = recommended_cuts[0] if recommended_cuts else ""
        first_zh = self.card_name_zh(first_cut) if first_cut else ""
        first_sc = scored_deck[0][0] if scored_deck else 0.0
        return DraftDecision(
            phase="REDRAFT_CUT",
            chosen_slot=0,
            chosen_card_id=first_cut,
            chosen_name_zh=first_zh,
            score=first_sc,
            reason=f"建议优先剔除：{', '.join(self.card_name_zh(c) for c in recommended_cuts)}",
            cut_card_ids=recommended_cuts,
            provider_id=self.provider_id,
        )
