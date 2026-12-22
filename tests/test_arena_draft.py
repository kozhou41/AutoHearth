"""End-to-end unit tests for Arena auto-draft, public stats feed, perception, runner, and RPC routes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from hshelm_operator.actuator import fsm_action
from hshelm_operator.actuator.arena_runner import (
    ArenaAutomationRunner,
    ArenaRunConfig,
    compute_mana_curve,
    summarize_drafted_deck,
)
from hshelm_operator.perception.arena_log import ArenaLogTracker, ensure_arena_log_config
from hshelm_operator.perception.arena_vision import ArenaVisionPerceiver
from hshelm_operator.perception.card_catalog import CardCatalog, default_catalog
from hshelm_protocol import DraftCandidate, DraftObservation
from hshelm_strategies.arena import (
    HsReplayArenaStatsFeed,
    PublicArenaDraftStrategy,
    parse_hsreplay_arena_payload,
)


@pytest.fixture(autouse=True)
def _isolated_arena_test_sandbox(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolate ui_config.json, HSHELM_HOME, stats warming, and real log.config from workspace/user state."""
    from engine import arena as engine_arena
    from engine import state as engine_state
    from hshelm_operator.actuator import arena_runner as ar_mod
    from hshelm_operator.perception import config as cfg_mod
    from hshelm_strategies.arena import hsreplay_feed as feed_mod

    cfg_file = tmp_path / "isolated_ui_config.json"
    monkeypatch.setenv("HSHELM_HOME", str(tmp_path))
    monkeypatch.setattr(cfg_mod, "CONFIG_PATH", cfg_file)
    monkeypatch.setattr(cfg_mod, "_UI_CONFIG_CACHE", None)
    monkeypatch.setattr(engine_state, "CONFIG_PATH", cfg_file)
    monkeypatch.setattr(ar_mod, "ensure_arena_log_config", lambda: {"arena_log_config_changed": False})
    isolated_feed = HsReplayArenaStatsFeed(
        cache_path=tmp_path / "isolated_hsreplay_cache.json",
        fetcher=lambda _u: (_ for _ in ()).throw(OSError("test network disabled")),
    )
    monkeypatch.setattr(feed_mod, "_DEFAULT_FEED", isolated_feed)
    monkeypatch.setattr(engine_arena, "_ensure_stats_warmed_async", lambda: None)
    cfg_mod.update_ui_config_keys({"name": "Tester#1234", "log_root": str(tmp_path), "strategy": "rule:midrange"})


def _sample_hsreplay_payload() -> dict[str, Any]:
    return {
        "data": {
            "ALL": [
                {
                    "card_id": "END_037",
                    "popularity": 1.2,
                    "avg_copies_in_deck": 1.0,
                    "win_rate": 58.5,
                    "drawn_win_rate": 61.2,
                    "played_win_rate": 63.0,
                    "num_games": 4200,
                    "draft_only": True,
                },
                {
                    "card_id": "TOT_332",
                    "popularity": 1.2,
                    "avg_copies_in_deck": 1.0,
                    "win_rate": 58.5,
                    "drawn_win_rate": 60.4,
                    "played_win_rate": 61.0,
                    "num_games": 4200,
                    "draft_only": False,
                    "package_only": True,
                    "package_key_card_ids": ["END_037"],
                },
                {
                    "card_id": "CS2_029",  # 火球术
                    "popularity": 18.0,
                    "avg_copies_in_deck": 1.35,
                    "win_rate": 56.2,
                    "drawn_win_rate": 58.8,
                    "played_win_rate": 61.5,
                    "num_games": 15000,
                    "draft_only": True,
                    "package_key_card_ids": ["END_037"],
                },
                {
                    "card_id": "CS2_032",  # 烈焰风暴
                    "popularity": 14.0,
                    "avg_copies_in_deck": 1.15,
                    "win_rate": 55.8,
                    "drawn_win_rate": 57.9,
                    "played_win_rate": 60.0,
                    "num_games": 12000,
                    "draft_only": True,
                    "package_key_card_ids": ["END_037"],
                },
                {
                    "card_id": "CS2_231",  # 小精灵 (weak filler)
                    "popularity": 0.4,
                    "avg_copies_in_deck": 1.0,
                    "win_rate": 43.0,
                    "drawn_win_rate": 41.5,
                    "played_win_rate": 40.0,
                    "num_games": 1800,
                    "draft_only": True,
                },
                {
                    "card_id": "CS2_172",  # 血沼迅猛龙 (2-drop minion)
                    "popularity": 9.5,
                    "avg_copies_in_deck": 1.2,
                    "win_rate": 52.0,
                    "drawn_win_rate": 52.6,
                    "played_win_rate": 51.8,
                    "num_games": 8000,
                    "draft_only": True,
                },
                {
                    "card_id": "CS2_186",  # 作战傀儡 (7-drop minion)
                    "popularity": 4.0,
                    "avg_copies_in_deck": 1.05,
                    "win_rate": 51.8,
                    "drawn_win_rate": 52.4,
                    "played_win_rate": 52.0,
                    "num_games": 6000,
                    "draft_only": True,
                },
                {
                    "card_id": "CS2_106",  # 炽炎战斧 (weapon)
                    "popularity": 12.0,
                    "avg_copies_in_deck": 1.3,
                    "win_rate": 53.0,
                    "drawn_win_rate": 53.5,
                    "played_win_rate": 54.0,
                    "num_games": 7500,
                    "draft_only": True,
                },
            ],
            "MAGE": [
                {
                    "card_id": "CS2_029",
                    "popularity": 32.0,
                    "avg_copies_in_deck": 1.4,
                    "win_rate": 57.5,
                    "drawn_win_rate": 59.6,
                    "played_win_rate": 62.0,
                    "num_games": 9500,
                    "draft_only": True,
                },
            ],
            "WARRIOR": [
                {
                    "card_id": "CS2_106",
                    "popularity": 25.0,
                    "avg_copies_in_deck": 1.3,
                    "win_rate": 48.2,
                    "drawn_win_rate": 49.5,
                    "played_win_rate": 50.1,
                    "num_games": 7000,
                    "draft_only": True,
                },
            ],
            "PRIEST": [
                {
                    "card_id": "CS2_231",
                    "popularity": 5.0,
                    "avg_copies_in_deck": 1.0,
                    "win_rate": 45.0,
                    "drawn_win_rate": 44.0,
                    "played_win_rate": 43.0,
                    "num_games": 4000,
                    "draft_only": True,
                },
            ],
        },
        "selected_params": [
            "ArenaGameTypeFilter.BGT_UNDERGROUND_ARENA",
            "ArenaTimestampRangeFilter.LAST_4_DAYS",
        ],
        "metadata": {"meta_period_id": 19},
    }


def test_hsreplay_feed_parsing_packages_and_disk_cache(tmp_path: Path) -> None:
    payload = _sample_hsreplay_payload()
    snap = parse_hsreplay_arena_payload(payload, fetched_at=1700000000.0, source="injected")
    assert "END_037" in snap.pool_card_ids
    assert "TOT_332" in snap.pool_card_ids
    assert snap.meta_period_id == 19
    assert snap.legendary_packages["END_037"] == ("CS2_029", "CS2_032", "TOT_332")
    assert snap.class_tiers["MAGE"].win_rate > snap.class_tiers["WARRIOR"].win_rate
    assert snap.class_tiers["WARRIOR"].win_rate > snap.class_tiers["PRIEST"].win_rate

    cache_file = tmp_path / "arena_stats_cache.json"
    calls = {"n": 0}

    def _fake_fetcher(_url: str) -> bytes:
        import json

        calls["n"] += 1
        return json.dumps(payload).encode("utf-8")

    feed = HsReplayArenaStatsFeed(cache_path=cache_file, fetcher=_fake_fetcher, clock=lambda: 1700000100.0)
    s1 = feed.snapshot(allow_network=True)
    assert s1 is not None and s1.source == "network"
    assert calls["n"] == 1
    assert cache_file.is_file()

    # Second feed instance should load from 24h disk cache without touching network
    feed2 = HsReplayArenaStatsFeed(
        cache_path=cache_file,
        fetcher=lambda _u: (_ for _ in ()).throw(RuntimeError("network disabled")),
        clock=lambda: 1700000500.0,
    )
    s2 = feed2.snapshot(allow_network=True)
    assert s2 is not None and s2.source == "cache"
    assert len(s2.pool_card_ids) == len(s1.pool_card_ids)


def test_public_arena_draft_strategy_hero_package_curve_and_offline_fallback(tmp_path: Path) -> None:
    cat = default_catalog()
    assert cat is not None
    feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "c.json")
    feed.load_from_payload(_sample_hsreplay_payload())
    strat = PublicArenaDraftStrategy(feed=feed, cards_by_id=cat.raw_cards_dict())

    # 1) Hero pick: Mage > Warrior > Priest
    hero_obs = DraftObservation(
        arena_mode="underground",
        phase="HERO_PICK",
        candidates=(
            DraftCandidate(slot=0, card_id="PRIEST", name_zh="牧师", hero_class="PRIEST", card_type="HERO"),
            DraftCandidate(slot=1, card_id="MAGE", name_zh="法师", hero_class="MAGE", card_type="HERO"),
            DraftCandidate(slot=2, card_id="WARRIOR", name_zh="战士", hero_class="WARRIOR", card_type="HERO"),
        ),
    )
    hero_dec = strat.decide_draft(hero_obs)
    assert hero_dec.chosen_slot == 1
    assert hero_dec.chosen_card_id == "MAGE"

    # 2) Legendary 1+3 package group pick
    leg_obs = DraftObservation(
        arena_mode="underground",
        phase="LEGENDARY_PACKAGE_PICK",
        hero_class="MAGE",
        pick_index=1,
        candidates=(
            DraftCandidate(
                slot=0,
                card_id="CS2_231",
                name_zh="小精灵",
                package_card_ids=("CS2_231", "CS2_231", "CS2_231"),
            ),
            DraftCandidate(
                slot=1,
                card_id="END_037",
                name_zh="末世的姆诺兹多",
                package_card_ids=("CS2_029", "CS2_032", "TOT_332"),
            ),
            DraftCandidate(
                slot=2,
                card_id="CS2_186",
                name_zh="作战傀儡",
                package_card_ids=("CS2_231", "CS2_231", "CS2_186"),
            ),
        ),
    )
    leg_dec = strat.decide_draft(leg_obs)
    assert leg_dec.chosen_slot == 1
    assert leg_dec.chosen_card_id == "END_037"
    assert leg_dec.evaluations[1].package_card_ids == ('CS2_029', 'CS2_032', 'TOT_332')

    # 3) Late-draft mana curve & weapon crowding adjustment:
    # Deck already has six 7-drops and two weapons, zero 2-drops -> 2-drop Raptor beats 7-drop Golem & 3rd Weapon!
    heavy_drafted = ("CS2_186",) * 6 + ("CS2_106",) * 2 + ("CS2_029",) * 12
    curve_obs = DraftObservation(
        arena_mode="underground",
        phase="CARD_PICK",
        hero_class="WARRIOR",
        pick_index=21,
        drafted_card_ids=heavy_drafted,
        candidates=(
            DraftCandidate(slot=0, card_id="CS2_186", name_zh="作战傀儡", card_type="MINION", cost=7),
            DraftCandidate(slot=1, card_id="CS2_106", name_zh="炽炎战斧", card_type="WEAPON", cost=3),
            DraftCandidate(slot=2, card_id="CS2_172", name_zh="血沼迅猛龙", card_type="MINION", cost=2),
        ),
    )
    curve_dec = strat.decide_draft(curve_obs)
    assert curve_dec.chosen_slot == 2

    # 4) Redraft Cut (35 cut 5): chooses weakest filler (Wisp CS2_231) to remove
    cut_obs = DraftObservation(
        arena_mode="underground",
        phase="REDRAFT_CUT",
        hero_class="MAGE",
        drafted_card_ids=("CS2_029", "CS2_032", "CS2_231"),
        candidates=(
            DraftCandidate(slot=0, card_id="CS2_029", name_zh="火球术"),
            DraftCandidate(slot=1, card_id="CS2_231", name_zh="小精灵"),
            DraftCandidate(slot=2, card_id="CS2_032", name_zh="烈焰风暴"),
        ),
    )
    cut_dec = strat.decide_draft(cut_obs)
    assert cut_dec.chosen_slot == 1
    assert cut_dec.chosen_card_id == "CS2_231"

    # 5) Offline fallback when public stats feed is empty
    offline_feed = HsReplayArenaStatsFeed(
        cache_path=tmp_path / "missing.json",
        fetcher=lambda _u: (_ for _ in ()).throw(OSError("offline")),
    )
    offline_strat = PublicArenaDraftStrategy(feed=offline_feed, cards_by_id=cat.raw_cards_dict())
    off_dec = offline_strat.decide_draft(
        DraftObservation(
            arena_mode="normal",
            phase="CARD_PICK",
            hero_class="MAGE",
            pick_index=1,
            candidates=(
                DraftCandidate(slot=0, card_id="CS2_231", name_zh="小精灵"),
                DraftCandidate(slot=1, card_id="CS2_029", name_zh="火球术"),
                DraftCandidate(slot=2, card_id="CS2_172", name_zh="血沼迅猛龙"),
            ),
        )
    )
    assert all(not ev.from_public_stats for ev in off_dec.evaluations)
    assert off_dec.chosen_card_id in ("CS2_029", "CS2_172")


def test_card_catalog_arena_resolution_including_taverns_of_time() -> None:
    cat = default_catalog()
    assert cat is not None
    assert cat.resolve_hero_class("HERO_08a") == "MAGE"
    assert cat.resolve_hero_class("HERO_11b") == "DEATHKNIGHT"
    assert cat.resolve_hero_class("吉安娜·普罗德摩尔") == "MAGE"
    assert cat.resolve_hero_class("死骑") == "DEATHKNIGHT"

    # TOT_332 ("姆诺兹多", set="TAVERNS_OF_TIME") is excluded from ladder but present in Arena pool_ids
    pool = frozenset({"TOT_332", "CS2_029"})
    hit = cat.resolve_arena_card("姆诺兹多", hero_class="MAGE", pool_ids=pool)
    assert hit is not None
    assert "TOT_332" in hit.ids
    assert hit.primary_id == "TOT_332"


def test_arena_log_config_and_tracker(tmp_path: Path) -> None:
    cfg_path = tmp_path / "log.config"
    cfg_path.write_text("[Power]\nLogLevel=1\nFilePrinting=true\n", encoding="utf-8")
    res = ensure_arena_log_config(cfg_path)
    assert res["arena_log_config_changed"] is True
    updated = cfg_path.read_text(encoding="utf-8")
    assert "[Arena]" in updated and "FilePrinting=true" in updated

    # Idempotent second call
    res2 = ensure_arena_log_config(cfg_path)
    assert res2["arena_log_config_changed"] is False

    session_dir = tmp_path / "Hearthstone_2026_12_21_12_00_00"
    session_dir.mkdir()
    arena_log = session_dir / "Arena.log"
    arena_log.write_text(
        "D 12:00:01.000 DraftManager.OnChoicesAndContents - Draft Deck ID: 9988, Hero CardID = HERO_08\n"
        "D 12:00:02.000 SetDraftMode - DRAFTING\n"
        "D 12:00:05.000 Client chooses: 末世的姆诺兹多 (END_037)\n"
        "D 12:00:08.000 Client chooses: 血沼迅猛龙 (CS2_172)\n",
        encoding="utf-8",
    )
    tracker = ArenaLogTracker(
        tmp_path,
        package_lookup=lambda cid: ("CS2_029", "CS2_032", "TOT_332") if cid == "END_037" else (),
    )
    tracker.sync()
    snap = tracker.snapshot()
    assert snap["hero_class"] == "MAGE"
    # 1st pick END_037 expands 1+3 = 4 cards, plus CS2_172 = 5 cards!
    assert snap["drafted_cards"] == ["END_037", "CS2_029", "CS2_032", "TOT_332", "CS2_172"]
    curve = compute_mana_curve(snap["drafted_cards"])
    assert sum(curve.values()) == 5
    rows = summarize_drafted_deck(snap["drafted_cards"])
    assert len(rows) == 5


@dataclass
class _FakeOcrLine:
    text: str
    confidence: float
    box: tuple[tuple[int, int], ...]


@dataclass
class _FakeOcrEvidence:
    lines: tuple[_FakeOcrLine, ...]


class _ScriptedOcrBackend:
    def __init__(self) -> None:
        self.current_lines: list[tuple[str, int, int]] = []

    def warmup_async(self) -> None:
        return None

    def recognize(self, _crop: Any, _stage: str, tag: str) -> _FakeOcrEvidence:
        if tag != "arena_full":
            return _FakeOcrEvidence(lines=())
        # Note: inspect_frame crops (180, 60, 1820, 1020), so offset local box by (-180, -60)
        out: list[_FakeOcrLine] = []
        for text, gx, gy in self.current_lines:
            lx, ly = gx - 180, gy - 60
            box = ((lx - 20, ly - 10), (lx + 20, ly - 10), (lx + 20, ly + 10), (lx - 20, ly + 10))
            out.append(_FakeOcrLine(text=text, confidence=0.96, box=box))
        return _FakeOcrEvidence(lines=tuple(out))


def test_arena_vision_and_runner_end_to_end_draft_to_start(tmp_path: Path) -> None:
    blank_frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    ocr = _ScriptedOcrBackend()
    perceiver = ArenaVisionPerceiver(ocr_backend=ocr)
    feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "runner_cache.json")
    feed.load_from_payload(_sample_hsreplay_payload())

    screens = [
        # 1) Main Menu
        [("传统对战", 960, 330), ("酒馆战棋", 960, 407), ("竞技模式", 960, 482)],
        # 2) Mode Select (Normal vs Underground)
        [("普通竞技场", 680, 520), ("地下竞技场", 1180, 520)],
        # 3) Hero Pick (3 heroes)
        [("选择英雄", 845, 135), ("牧师", 518, 520), ("法师", 845, 520), ("战士", 1172, 520)],
        # 4) Hero Confirm Modal
        [("选择英雄", 845, 135), ("确认", 960, 815)],
        # 5) 1st-pick Legendary Package Pick
        [("小精灵", 518, 460), ("末世的姆诺兹多", 845, 460), ("作战傀儡", 1172, 460)],
        # 6) Regular Card Pick
        [("小精灵", 518, 460), ("火球术", 845, 460), ("血沼迅猛龙", 1172, 460)],
        # 7) Ready-Up Screen (30/30)
        [("30/30", 1550, 930), ("开始", 1050, 885)],
    ]
    step_idx = {"i": 0}
    clicks: list[tuple[int, int]] = []
    battles_fought = {"count": 0}

    def _capture() -> tuple[Any, None]:
        idx = min(step_idx["i"], len(screens) - 1)
        ocr.current_lines = screens[idx]
        return blank_frame, None

    def _click(x: int, y: int) -> bool:
        clicks.append((x, y))
        step_idx["i"] += 1
        return True

    def _battle_runner() -> bool:
        battles_fought["count"] += 1
        runner.request_stop_after_game(True)
        return True

    cfg = ArenaRunConfig(
        arena_mode="underground",
        auto_battle=True,
        combat_strategy="rule:midrange",
        stability_frames=1,
        poll_interval_sec=0.01,
    )
    runner = ArenaAutomationRunner(
        cfg,
        feed=feed,
        perceiver=perceiver,
        capture_fn=_capture,
        click_fn=_click,
        battle_runner_fn=_battle_runner,
        sleep_fn=lambda _s: None,
    )
    final_snap = runner.run()

    assert battles_fought["count"] == 1
    assert final_snap["matches_played"] == 1
    assert final_snap["matches_won"] == 1
    assert final_snap["hero_class"] == "MAGE"
    # Clicked Main Menu (960,482) -> Underground (1180,520) -> Mage slot 1 (845,485) -> Confirm (960,815)
    # -> Murozond slot 1 (845,460) -> Fireball slot 1 (845,460) -> Start (1050,885)
    assert clicks[0] == (960, 482)
    assert clicks[1] == (1180, 520)
    assert clicks[2][0] == 845
    assert clicks[3] == (960, 815)
    assert clicks[4][0] == 845
    assert clicks[5][0] == 845
    assert clicks[6] == (1050, 885)


def test_fsm_runtime_strategy_override_is_non_destructive() -> None:
    baseline = fsm_action.effective_strategy_setting()
    try:
        fsm_action.set_runtime_strategy_override("rule:tempo")
        assert fsm_action.effective_strategy_setting() == "rule:tempo"
        assert fsm_action.effective_uses_box_ai() is False
    finally:
        fsm_action.set_runtime_strategy_override(None)
    assert fsm_action.effective_strategy_setting() == baseline


def test_rpc_server_arena_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine import arena as engine_arena
    from engine import rpc_server

    monkeypatch.setattr(engine_arena.sys, "platform", "darwin")
    data, code = rpc_server.dispatch_request("GET", "/api/arena/status")
    assert code == 200
    assert data["ok"] is True
    assert data["config"]["arena_mode"] == "normal"
    assert data["config"]["draft_source"] == "hsreplay"
    assert data["config"]["auto_battle"] is False
    assert data["capabilities"] == {
        "underground_enabled": False,
        "auto_battle_enabled": False,
        "hsbox_draft_enabled": False,
    }
    assert [opt["key"] for opt in data["draft_source_options"]] == ["hsreplay", "hsbox"]
    assert data["draft_source_options"][1]["disabled"] is True
    assert any(opt["key"] == "rule:midrange" for opt in data["combat_strategy_options"])

    # Saving underground / auto_battle / hsbox on macOS must safely coerce to normal / False / hsreplay
    save_res, save_code = rpc_server.dispatch_request(
        "POST",
        "/api/arena/config",
        body={
            "arena_mode": "underground",
            "draft_source": "hsbox",
            "auto_battle": True,
            "combat_strategy": "rule:tempo",
        },
    )
    assert save_code == 200 and save_res["ok"] is True
    assert save_res["config"]["arena_mode"] == "normal"
    assert save_res["config"]["draft_source"] == "hsreplay"
    assert save_res["config"]["auto_battle"] is False
    assert save_res["config"]["combat_strategy"] == "rule:tempo"

    # Explicit start requests for disabled capabilities on macOS must be rejected cleanly
    assert not engine_arena.api_arena_start({"arena_mode": "underground"})["ok"]
    assert not engine_arena.api_arena_start({"draft_source": "hsbox"})["ok"]
    assert not engine_arena.api_arena_start({"advising_only": False, "auto_battle": True})["ok"]

    # Windows enables HSBox draft source and auto_battle while still keeping Underground disabled
    monkeypatch.setattr(engine_arena.sys, "platform", "win32")
    win_status, win_code = rpc_server.dispatch_request("GET", "/api/arena/status")
    assert win_code == 200 and win_status["ok"] is True
    assert win_status["capabilities"] == {
        "underground_enabled": False,
        "auto_battle_enabled": True,
        "hsbox_draft_enabled": True,
    }
    assert win_status["draft_source_options"][1]["disabled"] is False
    win_save, win_save_code = rpc_server.dispatch_request(
        "POST",
        "/api/arena/config",
        body={"arena_mode": "underground", "draft_source": "hsbox", "auto_battle": True},
    )
    assert win_save_code == 200 and win_save["ok"] is True
    assert win_save["config"]["arena_mode"] == "normal"
    assert win_save["config"]["draft_source"] == "hsbox"
    assert win_save["config"]["auto_battle"] is True

    monkeypatch.undo()
    sys_snap, sys_code = rpc_server.dispatch_request("GET", "/api/status")
    assert sys_code == 200
    assert "arena" in sys_snap
    assert isinstance(sys_snap["arena"]["running"], bool)


def test_decision_to_dict_and_draft_only_and_ticket_gate(tmp_path: Path) -> None:
    from hshelm_operator.actuator.arena_runner import decision_to_dict

    blank_frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    ocr = _ScriptedOcrBackend()
    perceiver = ArenaVisionPerceiver(ocr_backend=ocr)
    feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "gate_cache.json")
    feed.load_from_payload(_sample_hsreplay_payload())

    # Ticket safety gate: waits without clicking when auto_new_ticket=False.
    ocr.current_lines = [("旅店通票", 960, 420), ("入场费", 960, 500), ("确认", 960, 810)]
    gate_clicks: list[tuple[int, int]] = []
    gate_runner = ArenaAutomationRunner(
        ArenaRunConfig(arena_mode="underground", auto_new_ticket=False, poll_interval_sec=0.01),
        feed=feed,
        perceiver=perceiver,
        capture_fn=lambda: (blank_frame, None),
        click_fn=lambda x, y: (gate_clicks.append((x, y)), True)[1],
        sleep_fn=lambda _s: gate_runner.request_stop("test_waiting"),
    )
    gate_snap = gate_runner.run()
    assert gate_snap["stopped_reason"] == "test_waiting"
    assert gate_clicks == []

    # Draft-only mode (auto_battle=False): stops cleanly at ready_up without clicking Start
    screens = [
        [("小精灵", 518, 460), ("末世的姆诺兹多", 845, 460), ("作战傀儡", 1172, 460)],
        [("30/30", 1550, 930), ("开始", 1050, 885)],
    ]
    idx = {"i": 0}
    draft_clicks: list[tuple[int, int]] = []

    def _cap():
        ocr.current_lines = screens[min(idx["i"], len(screens) - 1)]
        return blank_frame, None

    def _clk(x: int, y: int) -> bool:
        draft_clicks.append((x, y))
        idx["i"] += 1
        return True

    draft_runner = ArenaAutomationRunner(
        ArenaRunConfig(arena_mode="underground", auto_battle=False, stability_frames=1, poll_interval_sec=0.01),
        feed=feed,
        perceiver=perceiver,
        capture_fn=_cap,
        click_fn=_clk,
        sleep_fn=lambda _s: None,
    )
    draft_snap = draft_runner.run()
    assert draft_snap["stopped_reason"] == "draft_completed"
    assert len(draft_clicks) == 1  # Clicked card pick, did NOT click Start!
    last_dec = draft_snap["last_decision"]
    assert last_dec is not None
    assert last_dec["chosen_card_id"] == "END_037"
    assert len(last_dec["evaluations"]) == 3
    chosen_ev = next(e for e in last_dec["evaluations"] if e["chosen"])
    assert len(chosen_ev["package_cards"]) == 3


def test_p1_card_name_collisions_and_non_playable_boss_cards() -> None:
    cat = default_catalog()
    assert cat is not None
    # Non-collectible dungeon/monster-hunt abilities named "嘲讽" / "战吼" must never match as Arena cards
    assert cat.resolve_arena_card("嘲讽", hero_class="WARRIOR") is None
    assert cat.resolve_arena_card("战吼", hero_class="WARRIOR") is None

    blank_frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    ocr = _ScriptedOcrBackend()
    perceiver = ArenaVisionPerceiver(ocr_backend=ocr, catalog=cat)

    # CORE_EX1_096 ("战利品贮藏者") + DMF_113 ("免票入场") must classify as card_pick, NOT rewards or ticket_entry!
    ocr.current_lines = [
        ("战利品贮藏者", 518, 460),
        ("免票入场", 845, 460),
        ("火球术", 1172, 460),
    ]
    perc = perceiver.inspect_frame(blank_frame, hero_class="ROGUE", drafted_count=4)
    assert perc.screen == "card_pick"
    assert len(perc.candidates) == 3

    # Non-first-pick (drafted_count > 0) with a legendary candidate must NOT attach y=635..910 text as package cards
    ocr.current_lines = [
        ("小精灵", 518, 460),
        ("末世的姆诺兹多", 845, 460),
        ("血沼迅猛龙", 1172, 460),
        ("火球术", 845, 720),
    ]
    perc_mid = perceiver.inspect_frame(
        blank_frame,
        hero_class="MAGE",
        drafted_count=8,
        package_lookup=lambda cid: ("CS2_029", "CS2_032", "TOT_332") if cid == "END_037" else (),
    )
    assert perc_mid.screen == "card_pick"
    assert perc_mid.draft_phase == "CARD_PICK"
    murozond_cand = next(c for c in perc_mid.candidates if c.card_id == "END_037")
    assert murozond_cand.package_card_ids == ()


def test_p1_scorer_mechanical_race_reprint_lookup_and_zero_games_no_assert(tmp_path: Path) -> None:
    # 1) Empty payload must raise ValueError rather than wiping valid cache
    feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "guard.json")
    with pytest.raises(ValueError):
        feed.load_from_payload({"data": {}})

    # 2) Reprint class-bucket preference + zero-game row without ALL bucket must never raise AssertionError
    payload = {
        "data": {
            "ALL": [
                {
                    "card_id": "CS2_029",
                    "win_rate": 50.0,
                    "drawn_win_rate": 50.0,
                    "num_games": 5000,
                },
            ],
            "MAGE": [
                {
                    "card_id": "CORE_CS2_029",
                    "win_rate": 61.0,
                    "drawn_win_rate": 63.5,
                    "num_games": 4000,
                },
                {
                    "card_id": "CS2_231",
                    "win_rate": 0.0,
                    "drawn_win_rate": 0.0,
                    "num_games": 0,
                },
            ],
        }
    }
    feed.load_from_payload(payload)
    cards_by_id = {
        "CS2_029": {"id": "CS2_029", "name": "火球术", "type": "SPELL", "cost": 4, "cardClass": "MAGE", "collectible": True},
        "CORE_CS2_029": {"id": "CORE_CS2_029", "name": "火球术", "type": "SPELL", "cost": 4, "cardClass": "MAGE", "collectible": True},
        "CS2_231": {"id": "CS2_231", "name": "小精灵", "type": "MINION", "cost": 0, "attack": 1, "health": 1, "collectible": True},
        "MECH_1": {"id": "MECH_1", "name": "麦田傀儡", "type": "MINION", "cost": 3, "attack": 2, "health": 3, "race": "MECHANICAL", "collectible": True},
        "MECH_SYN": {
            "id": "MECH_SYN",
            "name": "跃迁金刚",
            "type": "MINION",
            "cost": 3,
            "attack": 3,
            "health": 3,
            "text": "<b>战吼：</b>如果你控制一个机械，抽一张牌。",
            "collectible": True,
        },
    }
    strat = PublicArenaDraftStrategy(feed=feed, cards_by_id=cards_by_id)

    # Candidate passes CS2_029, while MAGE bucket holds reprint CORE_CS2_029 -> must prefer MAGE bucket (63.5% drawn WR)
    obs = DraftObservation(
        arena_mode="underground",
        phase="CARD_PICK",
        hero_class="MAGE",
        pick_index=5,
        candidates=(
            DraftCandidate(slot=0, card_id="CS2_029", name_zh="火球术"),
            DraftCandidate(slot=1, card_id="CS2_231", name_zh="小精灵"),
        ),
    )
    dec = strat.decide_draft(obs)
    assert dec.evaluations[0].card_id == "CORE_CS2_029"
    assert dec.evaluations[0].drawn_win_rate == pytest.approx(63.5)
    assert dec.evaluations[1].num_games == 0

    # 3) MECHANICAL race normalization: 4 drafted mechs trigger positive "机械配合" instead of "缺机械底座" penalty
    delta, tags = strat.compute_deck_synergy_delta(
        "MECH_SYN",
        ("MECH_1", "MECH_1", "MECH_1", "MECH_1"),
        pick_index=18,
    )
    assert delta > 0
    assert any("机械配合" in t for t in tags)
    assert not any("缺机械底座" in t for t in tags)


def test_p1_arena_log_byte_tailing_cross_ticket_reset_and_package_echo_dedup(tmp_path: Path) -> None:
    # Repair LogLevel=2 -> LogLevel=1 in existing [Arena] block
    cfg_path = tmp_path / "log.config"
    cfg_path.write_text("[Arena]\nLogLevel=2\nFilePrinting=true\n", encoding="utf-8")
    res = ensure_arena_log_config(cfg_path)
    assert res["arena_log_config_changed"] is True
    assert "LogLevel=1" in cfg_path.read_text(encoding="utf-8")

    session_dir = tmp_path / "Hearthstone_2026_12_21_15_00_00"
    session_dir.mkdir()
    arena_log = session_dir / "Arena.log"

    # Write complete lines + a half-flushed line without trailing newline
    arena_log.write_bytes(
        (
            "D 15:00:01.000 DraftManager.OnChoicesAndContents - Draft Deck ID: 1001, Hero CardID = HERO_08\n"
            "D 15:00:02.000 Client chooses: 末世的姆诺兹多 (END_037)\n"
            # Echoed companion choices from the 1+3 package should be deduplicated!
            "D 15:00:02.050 Client chooses: 火球术 (CS2_029)\n"
            "D 15:00:02.060 Client chooses: 烈焰风暴 (CS2_032)\n"
            "D 15:00:02.070 Client chooses: 姆诺兹多 (TOT_332)\n"
            "D 15:00:03.000 DraftManager.OnChosen - wins=2 losses=1\n"
            "D 15:00:04.000 Client chooses: 血沼迅猛龙 (CS2_"
        ).encode("utf-8")
    )
    tracker = ArenaLogTracker(
        tmp_path,
        package_lookup=lambda cid: ("CS2_029", "CS2_032", "TOT_332") if cid == "END_037" else (),
    )
    tracker.sync()
    s1 = tracker.snapshot()
    assert s1["drafted_cards"] == ["END_037", "CS2_029", "CS2_032", "TOT_332"]
    assert s1["wins"] == 2 and s1["losses"] == 1

    # Complete the half-written line -> CS2_172 must now be parsed cleanly
    with arena_log.open("ab") as fp:
        fp.write(b"172)\n")
    tracker.sync()
    assert tracker.snapshot()["drafted_cards"] == ["END_037", "CS2_029", "CS2_032", "TOT_332", "CS2_172"]

    # Cross-ticket reset: new Draft Deck ID clears wins/losses and previous deck
    with arena_log.open("ab") as fp:
        fp.write(
            "D 16:00:00.000 DraftManager.OnChoicesAndContents - Draft Deck ID: 1002, Hero CardID = HERO_01\n".encode(
                "utf-8"
            )
        )
    tracker.sync()
    s2 = tracker.snapshot()
    assert s2["draft_deck_id"] == "1002"
    assert s2["hero_class"] == "WARRIOR"
    assert s2["drafted_cards"] == []
    assert s2["wins"] == 0 and s2["losses"] == 0


def test_p1_unadvanced_click_does_not_inflate_optimistic_count_and_bounded_redraft_cut(tmp_path: Path) -> None:
    blank_frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    ocr = _ScriptedOcrBackend()
    perceiver = ArenaVisionPerceiver(ocr_backend=ocr)
    feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "stall_cache.json")
    feed.load_from_payload(_sample_hsreplay_payload())

    # 1) Unadvanced screen after click must NOT record optimistic pick
    ocr.current_lines = [("小精灵", 518, 460), ("火球术", 845, 460), ("血沼迅猛龙", 1172, 460)]
    clicks = {"n": 0}

    def _stalled_click(_x: int, _y: int) -> bool:
        clicks["n"] += 1
        if clicks["n"] >= 2:
            runner.request_stop("stop_test")
        return True

    runner = ArenaAutomationRunner(
        ArenaRunConfig(arena_mode="normal", auto_battle=False, stability_frames=1, poll_interval_sec=0.01),
        feed=feed,
        perceiver=perceiver,
        capture_fn=lambda: (blank_frame, None),
        click_fn=_stalled_click,
        sleep_fn=lambda _s: None,
    )
    snap = runner.run()
    assert snap["drafted_count"] == 0

    # 2) Bounded redraft_cut stall detection stops safely with redraft_cut_manual_needed
    ocr.current_lines = [
        ("编辑套牌", 845, 130),
        ("35/30", 1550, 930),
        ("小精灵", 1550, 320),
        ("火球术", 1550, 360),
    ]
    cut_clicks: list[tuple[int, int]] = []
    cut_runner = ArenaAutomationRunner(
        ArenaRunConfig(arena_mode="underground", auto_battle=False, stability_frames=1, poll_interval_sec=0.01),
        feed=feed,
        perceiver=perceiver,
        capture_fn=lambda: (blank_frame, None),
        click_fn=lambda x, y: (cut_clicks.append((x, y)), True)[1],
        sleep_fn=lambda _s: None,
    )
    cut_snap = cut_runner.run()
    assert cut_snap["stopped_reason"] == "redraft_cut_manual_needed"
    assert len(cut_clicks) == 3


def test_p1_unavailable_combat_strategy_rejected_when_auto_battle_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine import arena as engine_arena

    monkeypatch.setattr(engine_arena.sys, "platform", "win32")
    res = engine_arena.api_arena_start(
        {"advising_only": False, "auto_battle": True, "combat_strategy": "ext:unmounted_missing_plugin"}
    )
    assert res["ok"] is False
    assert "不可用或未挂载" in res["error"]


def test_class_aware_curve_delta_split_and_spell_ratio_guard(tmp_path: Path) -> None:
    from hshelm_operator.actuator.arena_runner import decision_to_dict

    cat = default_catalog()
    assert cat is not None
    feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "curve_split.json")
    feed.load_from_payload(_sample_hsreplay_payload())
    strat = PublicArenaDraftStrategy(feed=feed, cards_by_id=cat.raw_cards_dict())

    # 1) Spell-heavy deck (14 spells + 2 minions = 12.5% minions): affordable 2-drop minion gets positive curve_delta
    #    and extra spell gets negative curve_delta; weapon crowding stays in synergy_delta (not curve_delta).
    spell_heavy = ("CS2_029",) * 12 + ("CS2_106",) * 2 + ("CS2_186",) * 2
    obs = DraftObservation(
        arena_mode="normal",
        phase="CARD_PICK",
        hero_class="HUNTER",
        pick_index=17,
        drafted_card_ids=spell_heavy,
        candidates=(
            DraftCandidate(slot=0, card_id="CS2_172", name_zh="血沼迅猛龙", card_type="MINION", cost=2),
            DraftCandidate(slot=1, card_id="CS2_029", name_zh="火球术", card_type="SPELL", cost=4),
            DraftCandidate(slot=2, card_id="CS2_106", name_zh="炽炎战斧", card_type="WEAPON", cost=3),
        ),
    )
    dec = strat.decide_draft(obs)
    raptor_ev, fireball_ev, axe_ev = dec.evaluations
    assert raptor_ev.curve_delta > 0.0
    assert fireball_ev.curve_delta < 0.0
    assert axe_ev.synergy_delta < 0.0 and axe_ev.curve_delta == 0.0

    # decision_to_dict must surface the real non-zero curve_delta to UI/overlay
    serialized = decision_to_dict(dec, cat)
    assert serialized is not None
    assert serialized["evaluations"][0]["curve_delta"] == pytest.approx(round(raptor_ev.curve_delta, 1))
    assert serialized["evaluations"][1]["curve_delta"] == pytest.approx(round(fireball_ev.curve_delta, 1))

    # 2) Class-aware curve: Hunter (tempo) rewards missing 2-drops more than Mage (control)
    mid_deck = ("CS2_186",) * 4 + ("CS2_029",) * 8
    h_curve, _, _ = strat.compute_deck_fit_breakdown("CS2_172", mid_deck, hero_class="HUNTER")
    m_curve, _, _ = strat.compute_deck_fit_breakdown("CS2_172", mid_deck, hero_class="MAGE")
    assert h_curve > m_curve > 0.0


def test_auto_use_and_gold_purchase_tavern_ticket_flows(tmp_path: Path) -> None:
    blank_frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    ocr = _ScriptedOcrBackend()
    perceiver = ArenaVisionPerceiver(ocr_backend=ocr)
    feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "gold_ticket_cache.json")
    feed.load_from_payload(_sample_hsreplay_payload())

    # Flow 1: Normal Arena 1-click direct 150 Gold buy button alongside 12 Runestone button
    # Main Menu -> Arena Landing ("竞技模式" + "入场") -> Ticket Shop Modal ("旅店通票", "12" Runestones, "●150" Gold)
    # -> Hero Pick -> Hero Confirm -> Card Pick -> Ready-Up (30/30)
    direct_screens = [
        [("传统对战", 960, 330), ("酒馆战棋", 960, 407), ("竞技模式", 960, 482)],
        [("竞技模式", 960, 120), ("旅店通票", 1410, 865), ("入场", 1485, 865)],
        [("旅店通票", 960, 260), ("12", 820, 760), ("●150", 1100, 760)],
        [("选择英雄", 845, 135), ("牧师", 518, 520), ("法师", 845, 520), ("战士", 1172, 520)],
        [("选择英雄", 845, 135), ("确认", 960, 815)],
        [("小精灵", 518, 460), ("末世的姆诺兹多", 845, 460), ("作战傀儡", 1172, 460)],
        [("30/30", 1550, 930), ("开始", 1050, 885)],
    ]
    d_idx = {"i": 0}
    d_clicks: list[tuple[int, int]] = []

    def _d_cap():
        ocr.current_lines = direct_screens[min(d_idx["i"], len(direct_screens) - 1)]
        return blank_frame, None

    def _d_clk(x: int, y: int) -> bool:
        d_clicks.append((x, y))
        d_idx["i"] += 1
        return True

    direct_runner = ArenaAutomationRunner(
        ArenaRunConfig(
            arena_mode="normal",
            auto_battle=False,
            auto_new_ticket=True,
            auto_buy_ticket_gold=True,
            stability_frames=1,
            poll_interval_sec=0.01,
        ),
        feed=feed,
        perceiver=perceiver,
        capture_fn=_d_cap,
        click_fn=_d_clk,
        sleep_fn=lambda _s: None,
    )
    direct_snap = direct_runner.run()
    assert direct_snap["stopped_reason"] == "draft_completed"
    # Clicked Main Menu (960,482) -> Landing 入场 (1485,865) -> 150 Gold (1100,760) [NEVER 12 Runestone (820,760)!]
    assert d_clicks[0] == (960, 482)
    assert d_clicks[1] == (1485, 865)
    assert d_clicks[2] == (1100, 760)
    assert (820, 760) not in d_clicks

    # Flow 2: 2-step Radio ("12符文石" + "150金币") + "购买" + Post-Purchase Toast ("确定") + Landing "入场"
    radio_screens = [
        [("普通竞技模式", 960, 120), ("入场", 1485, 865)],
        [("旅店通票", 960, 250), ("12符文石", 960, 560), ("150金币", 960, 650), ("购买", 960, 815)],
        [("旅店通票", 960, 250), ("12符文石", 960, 560), ("150金币", 960, 650), ("购买", 960, 815)],
        [("旅店通票", 960, 460), ("确定", 960, 810)],
        [("普通竞技模式", 960, 120), ("1入场", 1485, 865)],
        [("30/30", 1550, 930), ("开始", 1050, 885)],
    ]
    r_idx = {"i": 0}
    r_clicks: list[tuple[int, int]] = []

    def _r_cap():
        ocr.current_lines = radio_screens[min(r_idx["i"], len(radio_screens) - 1)]
        return blank_frame, None

    def _r_clk(x: int, y: int) -> bool:
        r_clicks.append((x, y))
        r_idx["i"] += 1
        return True

    radio_runner = ArenaAutomationRunner(
        ArenaRunConfig(
            arena_mode="normal",
            auto_battle=False,
            auto_new_ticket=True,
            auto_buy_ticket_gold=True,
            stability_frames=1,
            poll_interval_sec=0.01,
        ),
        feed=feed,
        perceiver=perceiver,
        capture_fn=_r_cap,
        click_fn=_r_clk,
        sleep_fn=lambda _s: None,
    )
    radio_snap = radio_runner.run()
    assert radio_snap["stopped_reason"] == "draft_completed"
    # Landing 入场 -> select 150金币 radio -> click 购买 -> dismiss toast 确定 -> click 1入场
    assert r_clicks == [(1485, 865), (960, 650), (960, 815), (960, 810), (1485, 865)]

    # Flow 3: Insufficient Gold text ("金币不足") or disabled/stalled 150 button pauses in awaiting_manual_entry (keeps overlay alive, never touches Runestones)
    ocr.current_lines = [("旅店通票", 960, 260), ("金币不足", 960, 520), ("12符文石", 820, 760), ("150金币", 1100, 760)]
    no_gold_clicks: list[tuple[int, int]] = []
    no_gold_stages: list[tuple[str, str]] = []
    no_gold_runner = ArenaAutomationRunner(
        ArenaRunConfig(arena_mode="normal", auto_battle=False, auto_new_ticket=True, auto_buy_ticket_gold=True, poll_interval_sec=0.01),
        feed=feed,
        perceiver=perceiver,
        capture_fn=lambda: (blank_frame, None),
        click_fn=lambda x, y: (no_gold_clicks.append((x, y)), True)[1],
        sleep_fn=lambda _s: (
            no_gold_stages.append((no_gold_runner.snapshot()["stage"], no_gold_runner.snapshot()["stage_note"])),
            no_gold_runner.request_stop("done_check") if len(no_gold_stages) >= 2 else None,
        )[1],
    )
    no_gold_runner.run()
    assert no_gold_stages and all(st == "awaiting_manual_entry" for st, _ in no_gold_stages)
    assert "金币不足" in no_gold_stages[0][1]
    assert no_gold_clicks == []

    # Stalled greyed-out 150 Gold button: clicks 150 once, sees no progress, transitions to awaiting_manual_entry (never 12!)
    ocr.current_lines = [("旅店通票", 960, 260), ("12", 820, 760), ("150", 1100, 760)]
    stalled_gold_clicks: list[tuple[int, int]] = []
    stalled_stages: list[tuple[str, str]] = []
    stalled_gold_runner = ArenaAutomationRunner(
        ArenaRunConfig(arena_mode="normal", auto_battle=False, auto_new_ticket=True, auto_buy_ticket_gold=True, poll_interval_sec=0.01),
        feed=feed,
        perceiver=perceiver,
        capture_fn=lambda: (blank_frame, None),
        click_fn=lambda x, y: (stalled_gold_clicks.append((x, y)), True)[1],
        sleep_fn=lambda _s: (
            stalled_stages.append((stalled_gold_runner.snapshot()["stage"], stalled_gold_runner.snapshot()["stage_note"])),
            stalled_gold_runner.request_stop("done_check") if len(stalled_stages) >= 3 else None,
        )[1],
    )
    stalled_gold_runner.run()
    assert any(st == "awaiting_manual_entry" and "金币" in note for st, note in stalled_stages)
    assert stalled_gold_clicks == [(1100, 760)]


