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


def test_hdt_upgraded_reprint_sum_loo_prior_curve_room_and_dead_card_levers(tmp_path: Path) -> None:
    from hshelm_strategies.arena.hsreplay_feed import leave_one_out_target

    cards_by_id = {
        "CS2_029": {"id": "CS2_029", "name": "火球术", "type": "SPELL", "cost": 4, "cardClass": "MAGE", "text": "造成6点伤害。", "collectible": True},
        "CORE_CS2_029": {"id": "CORE_CS2_029", "name": "火球术", "type": "SPELL", "cost": 4, "cardClass": "MAGE", "text": "造成6点伤害。", "collectible": True},
        "NEUT_A": {"id": "NEUT_A", "name": "中立测试卡", "type": "MINION", "cost": 3, "attack": 3, "health": 4, "cardClass": "NEUTRAL", "collectible": True},
        "TWO_DROP": {"id": "TWO_DROP", "name": "二费随从", "type": "MINION", "cost": 2, "attack": 3, "health": 2, "cardClass": "NEUTRAL", "collectible": True},
        "AMALGAM": {"id": "AMALGAM", "name": "融合怪", "type": "MINION", "cost": 3, "attack": 3, "health": 4, "race": "ALL", "cardClass": "NEUTRAL", "collectible": True},
        "REAL_DRAGON": {"id": "REAL_DRAGON", "name": "真正巨龙", "type": "MINION", "cost": 4, "attack": 4, "health": 5, "race": "DRAGON", "cardClass": "NEUTRAL", "collectible": True},
        "REAL_DEMON": {"id": "REAL_DEMON", "name": "恶魔随从", "type": "MINION", "cost": 2, "attack": 3, "health": 2, "race": "DEMON", "cardClass": "WARLOCK", "collectible": True},
        "PURE_DRAGON_SPELL": {
            "id": "PURE_DRAGON_SPELL", "name": "纯龙条件法术", "type": "SPELL", "cost": 3, "cardClass": "PRIEST",
            "text": "如果你的手牌中有龙牌，对所有敌方随从造成3点伤害。", "collectible": True,
        },
        "BASE_DRAGON_SPELL": {
            "id": "BASE_DRAGON_SPELL", "name": "带基础效果龙法术", "type": "SPELL", "cost": 1, "cardClass": "MAGE",
            "text": "召唤一个0/4并具有嘲讽的随从。如果你的手牌中有龙牌，再召唤一个。", "collectible": True,
        },
        "BODY_DRAGON_MINION": {
            "id": "BODY_DRAGON_MINION", "name": "合格身材龙随从", "type": "MINION", "cost": 5, "attack": 5, "health": 4, "cardClass": "NEUTRAL",
            "text": "<b>战吼：</b>如果你的手牌中有龙牌，造成3点伤害。", "collectible": True,
        },
        "PURE_DEMON_SPELL": {
            "id": "PURE_DEMON_SPELL", "name": "恶魔配合法术", "type": "SPELL", "cost": 3, "cardClass": "WARLOCK",
            "text": "使你的所有恶魔获得+2/+2。", "collectible": True,
        },
        "PURE_SECRET_CONT": {
            "id": "PURE_SECRET_CONT", "name": "远古谜团", "type": "SPELL", "cost": 2, "cardClass": "MAGE",
            "text": "从你的牌库中抽一张奥秘牌。其法力值消耗为（0）点。", "collectible": True,
        },
        "SD_MINION": {
            "id": "SD_MINION", "name": "法伤随从", "type": "MINION", "cost": 2, "attack": 2, "health": 2, "cardClass": "NEUTRAL",
            "mechanics": ["SPELLPOWER"], "text": "<b>法术伤害+1</b>", "collectible": True,
        },
        "ARENA_QUEST": {
            "id": "ARENA_QUEST", "name": "竞技场任务", "type": "SPELL", "cost": 1, "cardClass": "MAGE",
            "mechanics": ["QUEST"], "text": "<b>任务：</b>使用10张法术牌。", "collectible": True,
        },
        "HERO_CARD_NEW": {
            "id": "HERO_CARD_NEW", "name": "无数据英雄牌", "type": "HERO", "cost": 7, "health": 30, "cardClass": "MAGE",
            "rarity": "LEGENDARY", "collectible": True,
        },
    }

    # 1) Reprint summation + per-class tribe shares + pooled games-weighted class recentering
    payload = {
        "data": {
            "ALL": [
                {"card_id": "CORE_CS2_029", "win_rate": 60.0, "drawn_win_rate": 60.0, "num_games": 3000, "popularity": 10.0},
                {"card_id": "CS2_029", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 1000, "popularity": 5.0},
                {"card_id": "NEUT_A", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 1000, "popularity": 8.0},
            ],
            "MAGE": [
                {"card_id": "CORE_CS2_029", "win_rate": 60.0, "drawn_win_rate": 60.0, "num_games": 3000, "popularity": 20.0},
                {"card_id": "CS2_029", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 1000, "popularity": 10.0},
            ],
            "WARLOCK": [
                {"card_id": "NEUT_A", "win_rate": 60.0, "drawn_win_rate": 60.0, "num_games": 600, "popularity": 80.0},
                {"card_id": "REAL_DEMON", "win_rate": 54.0, "drawn_win_rate": 54.0, "num_games": 2000, "popularity": 20.0},
            ],
            "PALADIN": [
                {"card_id": "NEUT_A", "win_rate": 46.0, "drawn_win_rate": 46.0, "num_games": 400, "popularity": 99.0},
                {"card_id": "REAL_DEMON", "win_rate": 45.0, "drawn_win_rate": 45.0, "num_games": 20, "popularity": 1.0},
            ],
        }
    }
    snap = parse_hsreplay_arena_payload(payload, cards_by_id=cards_by_id)
    assert snap.all_cards["CS2_029"].num_games == 4000
    assert snap.all_cards["CORE_CS2_029"].drawn_win_rate == pytest.approx(58.0)
    assert snap.per_class["MAGE"]["CS2_029"].num_games == 4000
    assert snap.class_tribe_shares["WARLOCK"]["DEMON"] == pytest.approx(20.0)
    assert snap.class_tribe_shares["PALADIN"]["DEMON"] == pytest.approx(1.0)
    # Leave-One-Out target removes Warlock's 600 games @ 60% from ALL 1000 @ 50% -> remaining 400 @ 35%
    assert leave_one_out_target(50.0, 1000, 60.0, 600, fallback=50.0) == pytest.approx(35.0)
    assert leave_one_out_target(50.0, 100, 50.0, 95, fallback=49.0) == pytest.approx(49.0)

    feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "hdt_upgrade.json")
    feed._snapshot = snap
    strat = PublicArenaDraftStrategy(feed=feed, cards_by_id=cards_by_id, allow_network=False)

    # 2) Full-deck-room curve must NOT falsely penalize a 4th 2-drop at 6/30 (target is ~4.2+)
    early_deck = ("TWO_DROP",) * 3 + ("CS2_029",) * 3
    early_curve, _, _ = strat.compute_deck_fit_breakdown("TWO_DROP", early_deck, hero_class="MAGE", stats_snapshot=snap)
    assert early_curve >= 0.0

    # 3) Race.ALL amalgam must NOT disarm dead-card penalty; genuine Dragon DOES clear it
    deck_with_amalgam = ("AMALGAM",) + ("TWO_DROP",) * 14
    _, syn_amalgam, notes_amalgam = strat.compute_deck_fit_breakdown(
        "PURE_DRAGON_SPELL", deck_with_amalgam, hero_class="PRIEST", stats_snapshot=snap
    )
    assert syn_amalgam < -2.0
    assert any("缺龙底座" in n for n in notes_amalgam)

    deck_with_dragon = ("REAL_DRAGON",) + ("TWO_DROP",) * 14
    _, syn_dragon, _ = strat.compute_deck_fit_breakdown(
        "PURE_DRAGON_SPELL", deck_with_dragon, hero_class="PRIEST", stats_snapshot=snap
    )
    assert syn_dragon > 0.0

    # 4) Standalone body & independent Chinese clause get exact 0.25x dead-card attenuation; pronoun continuation does NOT
    deck_no_dragon = ("TWO_DROP",) * 15
    _, syn_pure_dead, _ = strat.compute_deck_fit_breakdown(
        "PURE_DRAGON_SPELL", deck_no_dragon, hero_class="PRIEST", stats_snapshot=snap
    )
    _, syn_base_clause, _ = strat.compute_deck_fit_breakdown(
        "BASE_DRAGON_SPELL", deck_no_dragon, hero_class="MAGE", stats_snapshot=snap
    )
    _, syn_body_minion, _ = strat.compute_deck_fit_breakdown(
        "BODY_DRAGON_MINION", deck_no_dragon, hero_class="PRIEST", stats_snapshot=snap
    )
    _, syn_secret_cont, _ = strat.compute_deck_fit_breakdown(
        "PURE_SECRET_CONT", deck_no_dragon, hero_class="MAGE", stats_snapshot=snap
    )
    assert syn_pure_dead < syn_base_clause < 0.0
    assert syn_pure_dead < syn_body_minion < 0.0
    assert abs(syn_base_clause) == pytest.approx(abs(syn_pure_dead) * 0.25, rel=0.05)
    assert abs(syn_body_minion) == pytest.approx(abs(syn_pure_dead) * 0.25, rel=0.05)
    assert abs(syn_secret_cont) == pytest.approx(abs(syn_pure_dead), rel=0.05)

    # 5) Class-availability damping: Warlock (20% Demons) gets much softer penalty than Paladin (1% Demons) at 10/30
    deck_10 = ("TWO_DROP",) * 10
    _, syn_wl, _ = strat.compute_deck_fit_breakdown("PURE_DEMON_SPELL", deck_10, hero_class="WARLOCK", stats_snapshot=snap)
    _, syn_pal, _ = strat.compute_deck_fit_breakdown("PURE_DEMON_SPELL", deck_10, hero_class="PALADIN", stats_snapshot=snap)
    assert syn_pal < syn_wl < 0.0
    assert abs(syn_wl) < abs(syn_pal) * 0.5

    # 6) Bidirectional tribal & spell-damage synergy + Quest penalty
    _, syn_member_for_payoff, notes_rev = strat.compute_deck_fit_breakdown(
        "REAL_DRAGON", ("PURE_DRAGON_SPELL", "PURE_DRAGON_SPELL"), hero_class="PRIEST", stats_snapshot=snap
    )
    assert syn_member_for_payoff > 0.5 and any("龙配合" in n for n in notes_rev)
    _, syn_sd, notes_sd = strat.compute_deck_fit_breakdown(
        "SD_MINION", ("CS2_029", "CS2_029"), hero_class="MAGE", stats_snapshot=snap
    )
    assert syn_sd >= 0.5 and any("法伤协同" in n for n in notes_sd)
    _, syn_quest, notes_q = strat.compute_deck_fit_breakdown(
        "ARENA_QUEST", ("TWO_DROP",) * 15, hero_class="MAGE", stats_snapshot=snap
    )
    assert syn_quest <= -2.5 and any("任务" in n for n in notes_q)

    # 7) Offline HERO card abstains to 50.0 (no hand-tuned +9.5 guess)
    assert strat.heuristic_base_score("HERO_CARD_NEW") == pytest.approx(50.0)


def test_hdt_audit_edge_cases_raptor_token_tutor_sidequest_aura_and_class_rank(tmp_path: Path) -> None:
    cards_by_id = {
        "YETI": {"id": "YETI", "name": "冰风雪人", "type": "MINION", "cost": 4, "attack": 4, "health": 5, "cardClass": "NEUTRAL", "collectible": True},
        "RAPTOR_SPELL": {
            "id": "RAPTOR_SPELL", "name": "卡纳莎的故事", "type": "SPELL", "cost": 1, "cardClass": "HUNTER",
            "text": "将十张法力值消耗为（1）的3/2的迅猛龙洗入你的牌库，这些迅猛龙具有“战吼：抽一张牌。”", "collectible": True,
        },
        "UNDEAD_TOKEN_SPELL": {
            "id": "UNDEAD_TOKEN_SPELL", "name": "耕地轮作", "type": "SPELL", "cost": 3, "cardClass": "DEATHKNIGHT",
            "text": "召唤四个1/1并具有突袭且会在回合结束时死亡的亡灵。", "collectible": True,
        },
        "MECH_TUTOR": {
            "id": "MECH_TUTOR", "name": "整备站", "type": "SPELL", "cost": 2, "cardClass": "ROGUE",
            "text": "从你的牌库中发现一张机械牌，使其获得+2/+1。", "collectible": True,
        },
        "DRAGON_RES": {
            "id": "DRAGON_RES", "name": "碧蓝誓言石", "type": "SPELL", "cost": 5, "cardClass": "MAGE",
            "text": "召唤在本局对战中死亡的你的龙。", "collectible": True,
        },
        "MECH_AURA": {
            "id": "MECH_AURA", "name": "发明家的光环", "type": "SPELL", "cost": 2, "cardClass": "PALADIN",
            "text": "你的机械的法力值消耗减少（1）点。持续2回合。", "collectible": True,
        },
        "UNDEAD_COPY_SPELL": {
            "id": "UNDEAD_COPY_SPELL", "name": "邪恶魂笼", "type": "SPELL", "cost": 3, "cardClass": "DEATHKNIGHT",
            "text": "使一个友方亡灵获得+2/+2。消耗5份残骸，召唤一个它的复制。", "collectible": True,
        },
        "SIDE_QUEST_CARD": {
            "id": "SIDE_QUEST_CARD", "name": "围攻城门", "type": "SPELL", "cost": 1, "cardClass": "NEUTRAL",
            "mechanics": ["SIDE_QUEST"], "text": "支线任务：使用亡灵或野兽牌，总计3张。", "collectible": True,
        },
        "PASSIVE_AURA_MINION": {
            "id": "PASSIVE_AURA_MINION", "name": "布莱恩·铜须", "type": "MINION", "cost": 3, "attack": 2, "health": 4,
            "cardClass": "NEUTRAL", "mechanics": ["AURA"], "text": "你的战吼会触发两次。", "collectible": True,
        },
        "AURA_PAYOFF": {
            "id": "AURA_PAYOFF", "name": "明日巨匠格尔宾", "type": "MINION", "cost": 8, "attack": 6, "health": 6,
            "cardClass": "PALADIN", "text": "奇闻 战吼：将每种不同的光环从你的牌库中置入战场。", "collectible": True,
        },
        "NAGA_GEN_RIDER": {
            "id": "NAGA_GEN_RIDER", "name": "绿洲歹徒", "type": "SPELL", "cost": 1, "cardClass": "DEMONHUNTER",
            "text": "发现一张纳迦牌。如果你在本牌在你手中时使用过纳迦牌，发现的牌法力值消耗减少（1）点。", "collectible": True,
        },
    }
    # Partial payload: MAGE (real 56%), HUNTER (real 44%), other 9 classes absent (0 games)
    payload = {
        "data": {
            "ALL": [
                {"card_id": "PASSIVE_AURA_MINION", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 500, "popularity": 10.0},
                {"card_id": "MECH_AURA", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 500, "popularity": 10.0},
            ],
            "MAGE": [
                {"card_id": "PASSIVE_AURA_MINION", "win_rate": 56.0, "drawn_win_rate": 56.0, "num_games": 500, "popularity": 50.0},
            ],
            "HUNTER": [
                {"card_id": "PASSIVE_AURA_MINION", "win_rate": 44.0, "drawn_win_rate": 44.0, "num_games": 500, "popularity": 50.0},
            ],
            "PALADIN": [
                {"card_id": "MECH_AURA", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 500, "popularity": 10.0},
                {"card_id": "PASSIVE_AURA_MINION", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 500, "popularity": 90.0},
            ],
        }
    }
    snap = parse_hsreplay_arena_payload(payload, cards_by_id=cards_by_id)
    # 1) Measured classes ALWAYS outrank 0-game missing classes (even HUNTER @ 44% < 50%!)
    assert snap.class_tiers["MAGE"].rank == 1
    assert snap.class_tiers["PALADIN"].rank == 2
    assert snap.class_tiers["HUNTER"].rank == 3
    assert snap.class_tiers["WARRIOR"].rank > 3
    # 2) Passive minion `AURA` (Brann) must NOT count as PALADIN_AURA; real Paladin Aura spell DOES
    assert "PALADIN_AURA" not in snap.class_category_shares.get("MAGE", {})
    assert snap.class_category_shares["PALADIN"]["PALADIN_AURA"] == pytest.approx(10.0)

    feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "audit_edges.json")
    feed._snapshot = snap
    strat = PublicArenaDraftStrategy(feed=feed, cards_by_id=cards_by_id, allow_network=False)
    deck15 = ("YETI",) * 15

    # 3) Raptor ("迅猛龙") and Undead token summoner ("耕地轮作") must NOT fire dead-card penalty
    _, syn_raptor, notes_raptor = strat.compute_deck_fit_breakdown("RAPTOR_SPELL", deck15, hero_class="HUNTER", stats_snapshot=snap)
    _, syn_token, notes_token = strat.compute_deck_fit_breakdown("UNDEAD_TOKEN_SPELL", deck15, hero_class="DEATHKNIGHT", stats_snapshot=snap)
    assert syn_raptor == 0.0 and not notes_raptor
    assert syn_token == 0.0 and not notes_token

    # 4) Tutor-from-deck ("整备站") & Resurrect ("碧蓝誓言石") MUST fire full dead-card penalty (-3.5 at 15/30)
    _, syn_tutor, _ = strat.compute_deck_fit_breakdown("MECH_TUTOR", deck15, hero_class="ROGUE", stats_snapshot=snap)
    _, syn_res, _ = strat.compute_deck_fit_breakdown("DRAGON_RES", deck15, hero_class="MAGE", stats_snapshot=snap)
    assert syn_tutor == pytest.approx(-3.5, abs=0.05)
    assert syn_res == pytest.approx(-3.5, abs=0.05)

    # 5) "持续2回合" ("发明家的光环") and "召唤一个它的复制" ("邪恶魂笼") are NOT standalone base effects -> full -3.5!
    _, syn_aura_dead, _ = strat.compute_deck_fit_breakdown("MECH_AURA", deck15, hero_class="ROGUE", stats_snapshot=snap)
    _, syn_copy_dead, _ = strat.compute_deck_fit_breakdown("UNDEAD_COPY_SPELL", deck15, hero_class="ROGUE", stats_snapshot=snap)
    assert syn_aura_dead == pytest.approx(-3.5, abs=0.05)
    assert syn_copy_dead == pytest.approx(-3.5, abs=0.05)

    # 6) Pure generator base sentence ("发现一张纳迦牌。") DOES get 0.25x attenuation (-0.88 at 15/30)
    _, syn_naga_gen, _ = strat.compute_deck_fit_breakdown("NAGA_GEN_RIDER", deck15, hero_class="DEMONHUNTER", stats_snapshot=snap)
    assert syn_naga_gen == pytest.approx(-0.88, abs=0.05)

    # 7) HearthstoneJSON `SIDE_QUEST` (underscore) triggers half-weight quest penalty (-1.5 at 15/30)
    _, syn_sq, notes_sq = strat.compute_deck_fit_breakdown("SIDE_QUEST_CARD", deck15, hero_class="MAGE", stats_snapshot=snap)
    assert syn_sq == pytest.approx(-1.5, abs=0.05) and any("任务" in n for n in notes_sq)

    # 8) Paladin Aura dead-card + positive synergy with drafted Paladin Aura
    _, syn_gelbin_dead, notes_gd = strat.compute_deck_fit_breakdown("AURA_PAYOFF", deck15, hero_class="ROGUE", stats_snapshot=snap)
    _, syn_gelbin_live, notes_gl = strat.compute_deck_fit_breakdown("AURA_PAYOFF", ("MECH_AURA",) * 2, hero_class="PALADIN", stats_snapshot=snap)
    assert syn_gelbin_dead == pytest.approx(-3.5, abs=0.05) and any("缺光环" in n for n in notes_gd)
    assert syn_gelbin_live > 0.5 and any("光环配合" in n for n in notes_gl)

    # 9) Second-pass review invariants:
    #    - CJK tooltip `\n` inside `如果你..., \n造成3点伤害。` must NOT look like an unconditional base clause
    #    - `随机使你手牌中一张暗影法术牌...` must trigger Shadow spell synergy (NOT be vetoed by bare `随机`)
    #    - Thin-sample blend (n=0 -> n=9 -> n=10 -> n=60) must glide monotonically without promoting unshrunk model scores
    #    - VANILLA (`VAN_*`) cards must NOT merge into modern reprint groups
    #    - `REDRAFT_CUT` clamps total_score >= 1.0 and removes reprint aliases from `rest`
    extra_cards = {
        **cards_by_id,
        "WRAPPED_COND": {
            "id": "WRAPPED_COND", "name": "折行条件法术", "type": "SPELL", "cost": 3, "cardClass": "MAGE",
            "text": "如果你的手牌中有龙牌，\n造成3点\n伤害。", "collectible": True,
        },
        "SHADOW_DISCOUNT": {
            "id": "SHADOW_DISCOUNT", "name": "飞翼影魔", "type": "MINION", "cost": 2, "attack": 2, "health": 3,
            "cardClass": "PRIEST", "text": "亡语：随机使你手牌中的一张暗影法术牌的法力值消耗减少（2）点。", "collectible": True,
        },
        "SHADOW_SPELL": {
            "id": "SHADOW_SPELL", "name": "暗言术", "type": "SPELL", "cost": 2, "spellSchool": "SHADOW",
            "cardClass": "PRIEST", "text": "造成$3点伤害。", "collectible": True,
        },
        "STRONG_LOC": {
            "id": "STRONG_LOC", "name": "强力地标", "type": "LOCATION", "cost": 3, "health": 3,
            "cardClass": "DEATHKNIGHT", "text": "召唤一个随从。", "collectible": True,
        },
        "HOLY_NOVA_MOD": {"id": "CS1_112", "name": "神圣新星", "type": "SPELL", "cost": 3, "cardClass": "PRIEST", "set": "LEGACY", "collectible": True},
        "HOLY_NOVA_VAN": {"id": "VAN_CS1_112", "name": "神圣新星", "type": "SPELL", "cost": 5, "cardClass": "PRIEST", "set": "VANILLA", "collectible": True},
    }
    strat2 = PublicArenaDraftStrategy(feed=feed, cards_by_id=extra_cards, allow_network=False)
    # 9a) Mid-sentence `，\n` inside conditional dragon spell gets full -3.5 (NOT 0.25x!)
    _, syn_wrap, _ = strat2.compute_deck_fit_breakdown("WRAPPED_COND", deck15, hero_class="ROGUE", stats_snapshot=snap)
    assert syn_wrap == pytest.approx(-3.5, abs=0.05)

    # 9b) "随机使你手牌中一张暗影法术牌..." triggers positive Shadow spell synergy
    _, syn_sh, notes_sh = strat2.compute_deck_fit_breakdown(
        "SHADOW_DISCOUNT", ("SHADOW_SPELL", "SHADOW_SPELL"), hero_class="PRIEST", stats_snapshot=snap
    )
    assert syn_sh > 0.3 and any("暗影法术协同" in n for n in notes_sh)

    # 9c) Thin-sample blend monotonicity: a Location with high heuristic score & 50% empirical WR must glide DOWN from n=0 -> 9 -> 10 -> 60 (zero cliff!)
    s_vals = []
    for n_games in (0, 9, 10, 60):
        p_mono = {
            "data": {
                "ALL": [
                    {"card_id": "YETI", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 1000},
                    *([{"card_id": "STRONG_LOC", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": n_games}] if n_games > 0 else []),
                ],
            }
        }
        sp_m = parse_hsreplay_arena_payload(p_mono, cards_by_id=extra_cards)
        b_sc, *_ = strat2.score_single_card_base("STRONG_LOC", "DEATHKNIGHT", sp_m)
        s_vals.append(b_sc)
    assert s_vals[0] >= s_vals[1] >= s_vals[2] >= s_vals[3] >= 49.5
    assert abs(s_vals[1] - s_vals[2]) < 2.0  # No cliff between n=9 and n=10!

    # 9d) VANILLA card must stay isolated from modern card
    p_van = {
        "data": {
            "ALL": [
                {"card_id": "CS1_112", "win_rate": 55.0, "drawn_win_rate": 55.0, "num_games": 1000},
                {"card_id": "VAN_CS1_112", "win_rate": 40.0, "drawn_win_rate": 40.0, "num_games": 1000},
            ]
        }
    }
    sp_v = parse_hsreplay_arena_payload(p_van, cards_by_id=extra_cards)
    assert sp_v.all_cards["CS1_112"].num_games == 1000
    assert sp_v.all_cards["VAN_CS1_112"].num_games == 1000

    # 9e) REDRAFT_CUT clamps weak dead cards to >= 1.0 (never negative)
    p_weak = {
        "data": {
            "ALL": [
                {"card_id": "YETI", "win_rate": 55.0, "drawn_win_rate": 55.0, "num_games": 1000},
                {"card_id": "MECH_TUTOR", "win_rate": 30.0, "drawn_win_rate": 30.0, "num_games": 1000},
            ]
        }
    }
    feed_w = HsReplayArenaStatsFeed(cache_path=tmp_path / "weak_cut.json")
    feed_w._snapshot = parse_hsreplay_arena_payload(p_weak, cards_by_id=extra_cards)
    strat_w = PublicArenaDraftStrategy(feed=feed_w, cards_by_id=extra_cards, allow_network=False)
    dec_cut = strat_w.decide_draft(
        DraftObservation(
            arena_mode="underground",
            phase="REDRAFT_CUT",
            hero_class="ROGUE",
            drafted_card_ids=("YETI",) * 34 + ("MECH_TUTOR",),
            candidates=(DraftCandidate(slot=0, card_id="MECH_TUTOR"),),
            redraft_cuts_remaining=5,
        )
    )
    assert dec_cut.evaluations[0].total_score >= 1.0

    # 10) Dual-class card (`cardClass=None`, `classes=[...]`) must NOT be tagged `is_neutral` in ridge features
    from hshelm_strategies.arena.scorer import _extract_ridge_features

    dual_card = {
        "id": "END_002", "name": "邪恶荒裔怪", "type": "MINION", "cost": 2, "attack": 2, "health": 3,
        "cardClass": None, "classes": ["DEATHKNIGHT", "ROGUE"], "collectible": True,
    }
    assert "is_neutral" not in _extract_ridge_features(dual_card)
    # No speculative spell-school synergy when 3 spells of a school exist with ZERO school payoffs
    _, syn_no_payoff, _ = strat2.compute_deck_fit_breakdown(
        "SHADOW_SPELL", ("SHADOW_SPELL",) * 3, hero_class="PRIEST", stats_snapshot=snap
    )
    assert syn_no_payoff == 0.0


def test_audit_p1_p2_full_regression_suite(tmp_path: Path) -> None:
    """Comprehensive regression tests closing all 10 P1 and 9 P2 external audit findings."""
    import dataclasses
    import json
    import threading
    import time
    from hshelm_operator.actuator.arena_runner import decision_to_dict

    cards_by_id = {
        "YETI": {"id": "YETI", "name": "冰风雪人", "type": "MINION", "cost": 4, "attack": 4, "health": 5, "cardClass": "NEUTRAL", "collectible": True},
        "BE_993": {"id": "BE_993", "name": "飞翼影魔", "type": "MINION", "cost": 3, "attack": 3, "health": 3, "cardClass": "NEUTRAL", "collectible": True},
        "DEEP_002": {"id": "DEEP_002", "name": "元素伙伴", "type": "SPELL", "cost": 3, "cardClass": "MAGE", "classes": ["HUNTER", "MAGE"], "collectible": True},
        "CS2_029": {"id": "CS2_029", "name": "火球术", "type": "SPELL", "cost": 4, "spellSchool": "FIRE", "cardClass": "MAGE", "text": "造成$6点伤害。", "collectible": True},
        "CORE_CS2_029": {"id": "CORE_CS2_029", "name": "火球术", "type": "SPELL", "cost": 4, "spellSchool": "FIRE", "cardClass": "MAGE", "text": "造成$6点伤害。", "collectible": True},
        "AT_021": {"id": "AT_021", "name": "小鬼骑士", "type": "MINION", "cost": 2, "attack": 3, "health": 2, "cardClass": "WARLOCK", "collectible": True},
        "CORE_AT_021": {"id": "CORE_AT_021", "name": "小鬼骑士", "type": "MINION", "cost": 2, "attack": 3, "health": 2, "cardClass": "WARLOCK", "collectible": True},
        "WON_099": {"id": "WON_099", "name": "小鬼骑士", "type": "MINION", "cost": 2, "attack": 3, "health": 2, "cardClass": "WARLOCK", "collectible": True},
        "CORE_ICC_910": {"id": "CORE_ICC_910", "name": "鬼灵匪贼", "type": "MINION", "cost": 6, "attack": 5, "health": 5, "cardClass": "ROGUE", "collectible": True},
        "ICC_910": {"id": "ICC_910", "name": "鬼灵匪贼", "type": "MINION", "cost": 5, "attack": 5, "health": 5, "cardClass": "ROGUE", "collectible": True},
        "EX1_559": {"id": "EX1_559", "name": "大法师安东尼达斯", "type": "MINION", "cost": 7, "attack": 5, "health": 7, "cardClass": "MAGE", "elite": True, "collectible": True},
        "CORE_EX1_559": {"id": "CORE_EX1_559", "name": "大法师安东尼达斯", "type": "MINION", "cost": 7, "attack": 5, "health": 7, "cardClass": "MAGE", "elite": True, "collectible": True},
        "TIME_209": {"id": "TIME_209", "name": "高山之王穆拉丁", "type": "MINION", "cost": 5, "attack": 4, "health": 6, "cardClass": "SHAMAN", "elite": True, "text": "奇闻", "collectible": True},
        "TIME_209t": {"id": "TIME_209t", "name": "高山之王的战锤", "type": "WEAPON", "cost": 3, "attack": 3, "health": 2, "cardClass": "SHAMAN", "elite": True},
        "TIME_209t2": {"id": "TIME_209t2", "name": "天神下凡形态", "type": "SPELL", "cost": 4, "cardClass": "SHAMAN", "elite": True, "text": "在本回合中，使一个友方角色获得+2攻击力和“在本角色攻击后，对所有敌人造成2点伤害”。"},
        "TIME_875t": {"id": "TIME_875t", "name": "莱恩国王", "type": "MINION", "cost": 4, "attack": 4, "health": 4, "cardClass": "ROGUE", "elite": True},
        "END_002": {"id": "END_002", "name": "邪恶荒裔怪", "type": "MINION", "cost": 4, "attack": 4, "health": 3, "cardClass": None, "classes": ["DEATHKNIGHT", "ROGUE"], "collectible": True},
        "CORE_TRL_111": {"id": "CORE_TRL_111", "name": "猎头者之斧", "type": "WEAPON", "cost": 2, "attack": 2, "health": 2, "durability": 0, "cardClass": "HUNTER", "text": "<b>战吼：</b>如果你控制一个野兽，便获得+1耐久度。", "collectible": True},
        "DRG_033": {"id": "DRG_033", "name": "烛火吐息", "type": "SPELL", "cost": 6, "cardClass": "MAGE", "text": "抽三张牌。如果你的手牌中有龙牌，这张牌的法力值消耗减少（3）点。", "collectible": True},
        "EX1_596": {"id": "EX1_596", "name": "恶魔之火", "type": "SPELL", "cost": 2, "cardClass": "WARLOCK", "text": "对一个随从造成$2点伤害，如果该随从是友方恶魔，则改为使其获得+2/+2。", "collectible": True},
        "AV_224": {"id": "AV_224", "name": "布置陷阱", "type": "SPELL", "cost": 3, "cardClass": "HUNTER", "text": "对一个随从造成$3点伤害，从你的牌库中施放一个奥秘。", "collectible": True},
        "JAM_008": {"id": "JAM_008", "name": "直播事故", "type": "SPELL", "cost": 5, "cardClass": "DEATHKNIGHT", "text": "消灭所有友方亡灵。再次召唤它们。", "collectible": True},
        "DEEP_034": {"id": "DEEP_034", "name": "页岩蛛", "type": "MINION", "cost": 2, "attack": 3, "health": 2, "race": "ELEMENTAL", "cardClass": "NEUTRAL", "text": "<b>战吼：</b>如果你在上个回合使用过元素牌，抽一张牌。", "collectible": True},
        "TTN_479": {"id": "TTN_479", "name": "烈焰亡魂", "type": "MINION", "cost": 2, "attack": 2, "health": 3, "race": "ELEMENTAL", "cardClass": "NEUTRAL", "collectible": True},
        "TTN_920": {"id": "TTN_920", "name": "天才米米尔隆", "type": "MINION", "cost": 3, "attack": 2, "health": 5, "race": "MECHANICAL", "cardClass": "ROGUE", "text": "在你使用一张机械牌后，随机获取一张小工具。", "collectible": True},
        "MECH_M": {"id": "MECH_M", "name": "吵吵机器人", "type": "MINION", "cost": 2, "attack": 1, "health": 2, "race": "MECHANICAL", "cardClass": "NEUTRAL", "collectible": True},
        "SCH_610": {"id": "SCH_610", "name": "动物保镖", "type": "SPELL", "cost": 8, "cardClass": "DRUID", "text": "从你的牌库中召唤两个法力值消耗小于或等于（5）点的野兽，并使其获得突袭。", "collectible": True},
        "BEAST_M": {"id": "BEAST_M", "name": "秃鹫信使", "type": "MINION", "cost": 3, "attack": 3, "health": 3, "race": "BEAST", "cardClass": "HUNTER", "collectible": True},
        "WW_822": {"id": "WW_822", "name": "巨龙魔像", "type": "MINION", "cost": 7, "attack": 3, "health": 4, "race": "DRAGON", "cardClass": "DRUID", "text": "嘲讽。战吼：你手牌中每有一张龙牌，召唤一个本随从的复制。", "collectible": True},
        "DRG_063": {"id": "DRG_063", "name": "龙喉偷猎者", "type": "MINION", "cost": 4, "attack": 4, "health": 4, "cardClass": "NEUTRAL", "text": "战吼：如果你的对手控制着一条龙，便获得+4/+4和突袭。", "collectible": True},
        "GDB_301": {"id": "GDB_301", "name": "超级新星", "type": "SPELL", "cost": 8, "spellSchool": "FIRE", "cardClass": "MAGE", "text": "用随机火焰法术牌填满你的手牌。", "collectible": True},
        "SW_028": {"id": "SW_028", "name": "开进码头", "type": "SPELL", "cost": 1, "cardClass": "WARRIOR", "text": "<b>任务线：</b>使用三张海盗牌。<b>奖励：</b>抽一张武器牌。", "collectible": True},
        "SW_450": {"id": "SW_450", "name": "巫师的计策", "type": "SPELL", "cost": 1, "cardClass": "MAGE", "text": "<b>任务线：</b>施放火焰，冰霜和奥术法术各一个。<b>奖励：</b>抽一张法术牌。", "collectible": True},
        "RLK_819": {"id": "RLK_819", "name": "永歌传送门", "type": "SPELL", "cost": 4, "cardClass": "HUNTER", "text": "召唤$1只4/4并具有突袭的山猫（受法术伤害加成影响）。", "collectible": True},
        "DAL_434": {"id": "DAL_434", "name": "奥术守望者", "type": "MINION", "cost": 3, "attack": 4, "health": 4, "cardClass": "NEUTRAL", "text": "除非你拥有法术伤害，否则无法进行攻击。", "collectible": True},
        "SP_M": {"id": "SP_M", "name": "坑道地卜师", "type": "MINION", "cost": 2, "attack": 2, "health": 2, "cardClass": "NEUTRAL", "mechanics": ["SPELLPOWER"], "text": "法术伤害+1", "collectible": True},
        "TOY_809": {"id": "TOY_809", "name": "纸板魔像", "type": "MINION", "cost": 4, "attack": 4, "health": 4, "cardClass": "PALADIN", "text": "战吼：使你手牌，牌库和战场上的光环持续时间提高1回合。", "collectible": True},
        "PAL_AURA": {"id": "PAL_AURA", "name": "发明家的光环", "type": "SPELL", "cost": 2, "cardClass": "PALADIN", "text": "你的机械的法力值消耗减少（1）点。持续2回合。", "collectible": True},
        "YOG_513": {"id": "YOG_513", "name": "邪恶魂笼", "type": "SPELL", "cost": 3, "cardClass": "DEATHKNIGHT", "text": "使一个友方亡灵获得+2/+2。消耗5份残骸，召唤一个它的复制。", "collectible": True},
        "UNDEAD_M": {"id": "UNDEAD_M", "name": "亡灵测试", "type": "MINION", "cost": 2, "attack": 2, "health": 2, "race": "UNDEAD", "cardClass": "DEATHKNIGHT", "collectible": True},
        "WEAK_1": {"id": "WEAK_1", "name": "极弱卡1", "type": "MINION", "cost": 5, "attack": 1, "health": 1, "cardClass": "ROGUE", "collectible": True},
        "WEAK_2": {"id": "WEAK_2", "name": "极弱卡2", "type": "MINION", "cost": 5, "attack": 1, "health": 1, "cardClass": "ROGUE", "collectible": True},
        "MID_CARD": {"id": "MID_CARD", "name": "中庸卡", "type": "MINION", "cost": 3, "attack": 3, "health": 4, "cardClass": "ROGUE", "collectible": True},
    }

    # P1-1 & P1-2: Unified continuous posterior (9 -> 10 games no cliff) + direct per-class LOO (DEEP_002 = exact 52.4%)
    def _make_be993_snap(druid_n: int) -> ArenaStatsSnapshot:
        return parse_hsreplay_arena_payload(
            {
                "selected_params": ["ArenaGameTypeFilter.BGT_UNDERGROUND_ARENA", "ArenaTimestampRangeFilter.LAST_4_DAYS"],
                "data": {
                    "ALL": [
                        {"card_id": "YETI", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 5000},
                        {"card_id": "BE_993", "win_rate": 52.6, "drawn_win_rate": 52.6, "num_games": 1989 + druid_n},
                        {"card_id": "DEEP_002", "win_rate": 50.5, "drawn_win_rate": 48.4, "num_games": 1575},
                        {"card_id": "TIME_875t", "win_rate": 49.0, "drawn_win_rate": 0.0, "num_games": 208},
                        {"card_id": "CORE_EX1_559", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 1000},
                        {"card_id": "CS2_029", "win_rate": 46.0, "drawn_win_rate": 46.0, "num_games": 2000, "avg_copies_in_deck": 1.2, "package_key_card_ids": ["CORE_EX1_559"]},
                        {"card_id": "TIME_209", "win_rate": 53.0, "drawn_win_rate": 53.0, "num_games": 1000},
                        {"card_id": "TIME_209t", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 1000, "avg_copies_in_deck": 1.0, "package_key_card_ids": ["TIME_209"]},
                        {"card_id": "TIME_209t2", "win_rate": 54.0, "drawn_win_rate": 54.0, "num_games": 1000, "avg_copies_in_deck": 1.0, "package_key_card_ids": ["TIME_209"]},
                    ],
                    "DRUID": [
                        {"card_id": "BE_993", "win_rate": 33.3, "drawn_win_rate": 33.3, "num_games": druid_n},
                        {"card_id": "YETI", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 1000},
                    ],
                    "PRIEST": [
                        {"card_id": "BE_993", "win_rate": 52.7, "drawn_win_rate": 52.7, "num_games": 1989},
                    ],
                    "MAGE": [
                        {"card_id": "DEEP_002", "win_rate": 49.0, "drawn_win_rate": 47.2, "num_games": 1148},
                    ],
                    "HUNTER": [
                        {"card_id": "DEEP_002", "win_rate": 54.6, "drawn_win_rate": 52.4, "num_games": 427},
                    ],
                    "ROGUE": [
                        {"card_id": "TIME_875t", "win_rate": 49.0, "drawn_win_rate": 0.0, "num_games": 208},
                        {"card_id": "WEAK_1", "win_rate": 32.0, "drawn_win_rate": 32.0, "num_games": 500},
                        {"card_id": "WEAK_2", "win_rate": 32.0, "drawn_win_rate": 32.0, "num_games": 500},
                        {"card_id": "MID_CARD", "win_rate": 51.0, "drawn_win_rate": 51.0, "num_games": 500},
                        {"card_id": "YETI", "win_rate": 55.0, "drawn_win_rate": 55.0, "num_games": 500},
                    ],
                    "DEATHKNIGHT": [
                        {"card_id": "UNDEAD_M", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 1000, "popularity": 25.0},
                        {"card_id": "YETI", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 1000, "popularity": 75.0},
                    ],
                },
            },
            cards_by_id=cards_by_id,
        )

    sn9 = _make_be993_snap(9)
    sn10 = _make_be993_snap(10)
    feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "audit_reg.json")
    feed._snapshot = sn9
    strat = PublicArenaDraftStrategy(feed=feed, cards_by_id=cards_by_id, allow_network=False)

    s9 = strat.score_single_card_base("BE_993", "DRUID", sn9)[0]
    s10 = strat.score_single_card_base("BE_993", "DRUID", sn10)[0]
    assert abs(s10 - s9) < 3.0  # Was -25.43 cliff!

    # Zero-game class row must NOT block a valid 1-9 game ALL row
    sn_zero_cls = parse_hsreplay_arena_payload(
        {
            "data": {
                "ALL": [{"card_id": "CS2_029", "win_rate": 56.0, "drawn_win_rate": 56.0, "num_games": 9}],
                "MAGE": [{"card_id": "CS2_029", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 0}],
            }
        },
        cards_by_id=cards_by_id,
    )
    _, dwr_zc, _, n_zc, pub_zc, _ = strat.score_single_card_base("CS2_029", "MAGE", sn_zero_cls)
    assert pub_zc is True and n_zc == 9 and dwr_zc == pytest.approx(56.0)

    # P1-2: DEEP_002 MAGE out-of-class prior equals exact HUNTER 52.4% (not 51.626% ALL-subtraction!)
    _, _, (o_wr, o_n, o_fb), _ = strat._lookup_card_stats(sn9, "DEEP_002", "MAGE")
    assert o_wr == pytest.approx(52.4) and o_n == 427 and o_fb is False

    # P1-3 & P2-1: Duplicate same-ID row is idempotent, copied snapshot doesn't double-count,
    # 3-printing representative ID is order-independent, and 6-mana vs 5-mana Spectral Pillager stay isolated
    dup_snap = parse_hsreplay_arena_payload(
        {
            "data": {
                "ALL": [
                    {"card_id": "BE_993", "win_rate": 52.6, "drawn_win_rate": 52.6, "num_games": 9},
                    {"card_id": "BE_993", "win_rate": 52.6, "drawn_win_rate": 52.6, "num_games": 9},
                    {"card_id": "CS2_029", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 1000},
                    {"card_id": "CORE_CS2_029", "win_rate": 60.0, "drawn_win_rate": 60.0, "num_games": 3000},
                    {"card_id": "CORE_ICC_910", "win_rate": 38.0, "drawn_win_rate": 38.0, "num_games": 3000},
                    {"card_id": "ICC_910", "win_rate": 60.0, "drawn_win_rate": 60.0, "num_games": 1000},
                ]
            }
        },
        cards_by_id=cards_by_id,
    )
    assert dup_snap.all_cards["BE_993"].num_games == 9
    assert dup_snap.all_cards["CORE_ICC_910"].num_games == 3000
    assert dup_snap.all_cards["ICC_910"].num_games == 1000
    copied_snap = dataclasses.replace(dup_snap, all_cards={k: dataclasses.replace(v) for k, v in dup_snap.all_cards.items()})
    _, fb_st, _, _ = strat._lookup_card_stats(copied_snap, "CS2_029", "MAGE")
    assert fb_st is not None and fb_st.num_games == 4000

    p3_fwd = parse_hsreplay_arena_payload(
        {"data": {"ALL": [
            {"card_id": "AT_021", "win_rate": 55.0, "drawn_win_rate": 55.0, "num_games": 100},
            {"card_id": "CORE_AT_021", "win_rate": 54.0, "drawn_win_rate": 54.0, "num_games": 90},
            {"card_id": "WON_099", "win_rate": 59.0, "drawn_win_rate": 59.0, "num_games": 150},
        ]}},
        cards_by_id=cards_by_id,
    )
    p3_rev = parse_hsreplay_arena_payload(
        {"data": {"ALL": [
            {"card_id": "WON_099", "win_rate": 59.0, "drawn_win_rate": 59.0, "num_games": 150},
            {"card_id": "CORE_AT_021", "win_rate": 54.0, "drawn_win_rate": 54.0, "num_games": 90},
            {"card_id": "AT_021", "win_rate": 55.0, "drawn_win_rate": 55.0, "num_games": 100},
        ]}},
        cards_by_id=cards_by_id,
    )
    assert p3_fwd.all_cards["AT_021"].card_id == "WON_099" == p3_rev.all_cards["AT_021"].card_id

    # P1-4 & P2-6: Fabled TIME_209 has exact 2 unique companions (1+2); EX1_559 alias finds 3x Fireball
    assert sn9.lookup_package_ids("TIME_209") == ("TIME_209t", "TIME_209t2")
    assert sn9.lookup_package_ids("EX1_559") == ("CS2_029", "CS2_029", "CS2_029")

    # P1-5, P1-6, P2-3, P2-5: Base-effect exemptions, triggers, anti-enemy, questlines, spell damage, pick-30 picks_left=0
    deck15 = ("YETI",) * 15
    deck29 = ("YETI",) * 29
    assert strat.compute_deck_fit_breakdown("CORE_TRL_111", deck29, hero_class="HUNTER")[1] == pytest.approx(-1.69, abs=0.05)
    assert strat.compute_deck_fit_breakdown("DRG_033", deck15, hero_class="MAGE")[1] == pytest.approx(-0.88, abs=0.05)
    assert strat.compute_deck_fit_breakdown("EX1_596", deck15, hero_class="WARLOCK")[1] == pytest.approx(-0.88, abs=0.05)
    assert strat.compute_deck_fit_breakdown("AV_224", deck15, hero_class="HUNTER")[1] == pytest.approx(-0.88, abs=0.05)
    assert strat.compute_deck_fit_breakdown("JAM_008", deck15, hero_class="DEATHKNIGHT")[1] == pytest.approx(-3.50, abs=0.05)
    assert strat.compute_deck_fit_breakdown("DEEP_034", ("TTN_479", "TTN_479"), hero_class="MAGE")[1] > 0.5
    assert strat.compute_deck_fit_breakdown("TTN_920", ("MECH_M", "MECH_M"), hero_class="ROGUE")[1] > 0.5
    assert strat.compute_deck_fit_breakdown("SCH_610", ("BEAST_M", "BEAST_M"), hero_class="DRUID")[1] > 0.5
    assert strat.compute_deck_fit_breakdown("TOY_809", ("PAL_AURA", "PAL_AURA"), hero_class="PALADIN")[1] > 0.5
    assert strat.compute_deck_fit_breakdown("WW_822", deck29, hero_class="DRUID")[1] < -5.0
    assert strat.compute_deck_fit_breakdown("DRG_063", ("WW_822", "WW_822"), hero_class="MAGE")[1] == 0.0
    assert strat.compute_deck_fit_breakdown("GDB_301", ("CS2_029", "CS2_029"), hero_class="MAGE")[1] == 0.0
    assert strat.compute_deck_fit_breakdown("SW_028", deck15, hero_class="WARRIOR")[1] == pytest.approx(-3.0, abs=0.05)
    assert strat.compute_deck_fit_breakdown("SW_450", ("CS2_029", "CS2_029"), hero_class="MAGE")[1] > -0.1  # Fire school +0.5 offsets quest -0.4!
    assert strat.compute_deck_fit_breakdown("RLK_819", ("SP_M",), hero_class="HUNTER")[1] == pytest.approx(0.4, abs=0.05)
    assert strat.compute_deck_fit_breakdown("DAL_434", ("CS2_029", "CS2_029"), hero_class="MAGE")[1] == 0.0
    assert strat.compute_deck_fit_breakdown("TIME_209t2", ("SP_M",), hero_class="SHAMAN")[1] == 0.0
    # Pick 30 (29 drafted) has picks_left == 0 -> full -7.0 * (29/30) = -6.77 even for DK with 25% Undead!
    assert strat.compute_deck_fit_breakdown("YOG_513", deck29, hero_class="DEATHKNIGHT", stats_snapshot=sn9)[1] == pytest.approx(-6.77, abs=0.05)

    # P1-8, P1-9, P2-7: Mode source note, King Llane authentic deck WR metric, package_mean_score != base_score, dual-class label
    dec_llane = strat.decide_draft(
        DraftObservation(arena_mode="normal", phase="CARD_PICK", hero_class="ROGUE", candidates=(DraftCandidate(slot=0, card_id="TIME_875t"),))
    )
    ev_ll = dec_llane.evaluations[0]
    assert ev_ll.drawn_win_rate is None and ev_ll.deck_win_rate == pytest.approx(49.0)
    assert ev_ll.win_rate_metric == "deck" and "套牌胜率" in ev_ll.reason
    assert "地下竞技场" in ev_ll.data_source_note

    dec_pkg = strat.decide_draft(
        DraftObservation(arena_mode="normal", phase="LEGENDARY_PACKAGE_PICK", hero_class="MAGE", candidates=(DraftCandidate(slot=0, card_id="EX1_559"),))
    )
    ev_pkg = dec_pkg.evaluations[0]
    assert ev_pkg.package_mean_score is not None and abs(ev_pkg.package_mean_score - ev_pkg.base_score) > 5.0

    # P1-10: REDRAFT_CUT refuses to auto-click off-target visible card & honors redraft_cuts_remaining=0 & 31-card deck=1 cut
    deck35 = ("WEAK_1",) * 3 + ("WEAK_2",) * 2 + ("MID_CARD",) + ("YETI",) * 29
    dec_off = strat.decide_draft(
        DraftObservation(
            arena_mode="underground",
            phase="REDRAFT_CUT",
            hero_class="ROGUE",
            drafted_card_ids=deck35,
            candidates=(DraftCandidate(slot=0, card_id="MID_CARD"), DraftCandidate(slot=1, card_id="YETI")),
        )
    )
    assert dec_off.chosen_slot == -1 and len(dec_off.cut_card_ids) == 5
    dec_31 = strat.decide_draft(
        DraftObservation(arena_mode="underground", phase="REDRAFT_CUT", hero_class="ROGUE", drafted_card_ids=("WEAK_1",) + ("YETI",) * 30)
    )
    assert len(dec_31.cut_card_ids) == 1
    dec_zero = strat.decide_draft(
        DraftObservation(arena_mode="underground", phase="REDRAFT_CUT", hero_class="ROGUE", drafted_card_ids=deck35, redraft_cuts_remaining=0)
    )
    assert dec_zero.chosen_slot == -1 and dec_zero.cut_card_ids == ()

    # P2-2: Partial snapshot with only MAGE must pick MAGE over unmeasured DEATHKNIGHT
    sn_mage_only = parse_hsreplay_arena_payload(
        {"data": {"MAGE": [{"card_id": "CS2_029", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 500}]}},
        cards_by_id=cards_by_id,
    )
    feed_mo = HsReplayArenaStatsFeed(cache_path=tmp_path / "mage_only.json")
    feed_mo._snapshot = sn_mage_only
    strat_mo = PublicArenaDraftStrategy(feed=feed_mo, cards_by_id=cards_by_id, allow_network=False)
    dec_h = strat_mo.decide_draft(
        DraftObservation(
            arena_mode="normal",
            phase="HERO_PICK",
            candidates=(
                DraftCandidate(slot=0, card_id="DEATHKNIGHT", hero_class="DEATHKNIGHT"),
                DraftCandidate(slot=1, card_id="MAGE", hero_class="MAGE"),
            ),
        )
    )
    assert dec_h.chosen_card_id == "MAGE"

    # P2-8 & P2-9: Unknown bucket / all-zero rejected, giant fetched_at never raises OverflowError,
    # concurrent cold-start coalesces to 1 fetch, and older disk read cannot roll back newer memory snapshot
    bad_feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "bad.json")
    with pytest.raises(ValueError):
        bad_feed.load_from_payload({"data": {"ALL": [], "UNKNOWN_BUCKET": [{"card_id": "CS2_029", "win_rate": 50.0, "num_games": 100}]}})
    with pytest.raises(ValueError):
        bad_feed.load_from_payload({"data": {"ALL": [{"card_id": "CS2_029", "win_rate": 50.0, "num_games": 0}]}})

    huge_cache = tmp_path / "huge_ts.json"
    huge_cache.write_text(
        json.dumps({"fetched_at": 1e30, "url": bad_feed.url, "payload": {"data": {"ALL": [{"card_id": "CS2_029", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 100}]}}}),
        encoding="utf-8",
    )
    huge_feed = HsReplayArenaStatsFeed(cache_path=huge_cache)
    st_dict = huge_feed.status_dict(allow_network=False)
    assert st_dict["loaded"] is True and st_dict["updated_at"] is not None

    fetch_count = {"n": 0}
    barrier = threading.Barrier(4)
    valid_bytes = json.dumps({"data": {"ALL": [{"card_id": "CS2_029", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 100}]}}).encode("utf-8")

    def _slow_fetch(_url: str) -> bytes:
        fetch_count["n"] += 1
        time.sleep(0.05)
        return valid_bytes

    conc_feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "conc.json", fetcher=_slow_fetch)
    results: list[Optional[ArenaStatsSnapshot]] = []

    def _worker() -> None:
        barrier.wait()
        results.append(conc_feed.snapshot(allow_network=True))

    threads = [threading.Thread(target=_worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert fetch_count["n"] == 1 and len(results) == 4 and all(r is not None for r in results)

    # Older snapshot cannot overwrite newer snapshot via `_publish_snapshot`
    newer = parse_hsreplay_arena_payload({"data": {"ALL": [{"card_id": "CS2_029", "win_rate": 55.0, "drawn_win_rate": 55.0, "num_games": 200}]}}, fetched_at=2000.0, cards_by_id=cards_by_id)
    older = parse_hsreplay_arena_payload({"data": {"ALL": [{"card_id": "CS2_029", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 100}]}}, fetched_at=1000.0, cards_by_id=cards_by_id)
    conc_feed._publish_snapshot(newer, force_replace=True)
    published = conc_feed._publish_snapshot(older)
    assert published.fetched_at == 2000.0

    # P2-7 dual-class serialization in decision_to_dict
    class _MiniCat:
        def raw_cards_dict(self) -> dict[str, dict[str, Any]]:
            return cards_by_id

    dec_dual = strat.decide_draft(
        DraftObservation(arena_mode="normal", phase="CARD_PICK", hero_class="ROGUE", candidates=(DraftCandidate(slot=0, card_id="END_002"),))
    )
    ser_dual = decision_to_dict(dec_dual, _MiniCat())
    assert ser_dual is not None and ser_dual["evaluations"][0]["hero_class"] == "DEATHKNIGHT/ROGUE"
    assert "死亡骑士" in ser_dual["evaluations"][0]["hero_class_zh"] and "潜行者" in ser_dual["evaluations"][0]["hero_class_zh"]


def test_audit_review_table_remaining_assertions(tmp_path: Path) -> None:
    """Locks down the remaining assertions from ArenaReview.md's 8-row recommended test table."""
    import concurrent.futures
    import json
    import re
    import threading
    from unittest.mock import patch

    from hshelm_strategies.arena.scorer import _RIDGE_WEIGHTS, _extract_ridge_features

    cards_by_id = {
        "YETI": {"id": "YETI", "name": "冰风雪人", "type": "MINION", "cost": 4, "attack": 4, "health": 5, "cardClass": "NEUTRAL", "collectible": True},
        "TWO_M": {"id": "TWO_M", "name": "二费白板", "type": "MINION", "cost": 2, "attack": 2, "health": 3, "cardClass": "NEUTRAL", "collectible": True},
        "SPELL_3": {"id": "SPELL_3", "name": "三费法术", "type": "SPELL", "cost": 3, "cardClass": "MAGE", "text": "抽一张牌。", "collectible": True},
        "DEEP_002": {"id": "DEEP_002", "name": "元素伙伴", "type": "SPELL", "cost": 3, "cardClass": "MAGE", "classes": ["HUNTER", "MAGE"], "collectible": True},
        "END_002": {"id": "END_002", "name": "邪恶荒裔怪", "type": "MINION", "cost": 4, "attack": 4, "health": 3, "cardClass": None, "classes": ["DEATHKNIGHT", "ROGUE"], "collectible": True},
        "WW_825": {"id": "WW_825", "name": "落日灵龙菲伊", "type": "MINION", "cost": 9, "attack": 4, "health": 12, "race": "DRAGON", "cardClass": "DRUID", "mechanics": ["LIFESTEAL", "RUSH", "TAUNT"], "text": "突袭。吸血。嘲讽。在本局对战中，你每召唤一条龙，本牌的法力值消耗便减少（1）点。", "collectible": True},
        "DRG_M": {"id": "DRG_M", "name": "迷时始祖幼龙", "type": "MINION", "cost": 5, "attack": 5, "health": 5, "race": "DRAGON", "cardClass": "NEUTRAL", "collectible": True},
        "WW_807": {"id": "WW_807", "name": "秃鹫信使", "type": "MINION", "cost": 2, "attack": 2, "health": 3, "race": "BEAST", "cardClass": "HUNTER", "collectible": True},
        "BEAST_PAY": {"id": "BEAST_PAY", "name": "驯兽师", "type": "MINION", "cost": 4, "attack": 4, "health": 3, "cardClass": "HUNTER", "text": "战吼：使一个友方野兽获得+2/+2并具有嘲讽。", "collectible": True},
        "TTN_854": {"id": "TTN_854", "name": "发明家的光环", "type": "SPELL", "cost": 2, "cardClass": "PALADIN", "text": "你的机械的法力值消耗减少（1）点。持续2回合。", "collectible": True},
        "TOY_809": {"id": "TOY_809", "name": "纸板魔像", "type": "MINION", "cost": 4, "attack": 4, "health": 4, "cardClass": "PALADIN", "text": "战吼：使你手牌，牌库和战场上的光环持续时间提高1回合。", "collectible": True},
        "EX1_559": {"id": "EX1_559", "name": "大法师安东尼达斯", "type": "MINION", "cost": 7, "attack": 5, "health": 7, "cardClass": "MAGE", "elite": True, "collectible": True},
        "CORE_EX1_559": {"id": "CORE_EX1_559", "name": "大法师安东尼达斯", "type": "MINION", "cost": 7, "attack": 5, "health": 7, "cardClass": "MAGE", "elite": True, "collectible": True},
        "CS2_029": {"id": "CS2_029", "name": "火球术", "type": "SPELL", "cost": 4, "spellSchool": "FIRE", "cardClass": "MAGE", "text": "造成$6点伤害。", "collectible": True},
        "TIE_A": {"id": "TIE_A", "name": "平分卡A", "type": "MINION", "cost": 5, "attack": 1, "health": 1, "cardClass": "ROGUE", "collectible": True},
        "TIE_B": {"id": "TIE_B", "name": "平分卡B", "type": "MINION", "cost": 5, "attack": 1, "health": 1, "cardClass": "ROGUE", "collectible": True},
        "TOP_CARD": {"id": "TOP_CARD", "name": "顶级强卡", "type": "MINION", "cost": 2, "attack": 4, "health": 4, "cardClass": "HUNTER", "collectible": True},
    }

    # 1. Row 1: Out-of-class remaining count m=9 -> m=10 continuity on DEEP_002
    def _mk_rem(rem_n: int) -> ArenaStatsSnapshot:
        return parse_hsreplay_arena_payload(
            {
                "data": {
                    "ALL": [
                        {"card_id": "YETI", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 5000},
                        {"card_id": "DEEP_002", "win_rate": 55.0, "drawn_win_rate": 55.0, "num_games": 60 + rem_n},
                    ],
                    "MAGE": [{"card_id": "DEEP_002", "win_rate": 47.2, "drawn_win_rate": 47.2, "num_games": 60}],
                    "HUNTER": [{"card_id": "DEEP_002", "win_rate": 70.0, "drawn_win_rate": 70.0, "num_games": rem_n}],
                }
            },
            cards_by_id=cards_by_id,
        )

    feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "rem.json")
    strat = PublicArenaDraftStrategy(feed=feed, cards_by_id=cards_by_id, allow_network=False)
    s_rem8 = strat.score_single_card_base("DEEP_002", "MAGE", _mk_rem(8))[0]
    s_rem9 = strat.score_single_card_base("DEEP_002", "MAGE", _mk_rem(9))[0]
    s_rem10 = strat.score_single_card_base("DEEP_002", "MAGE", _mk_rem(10))[0]
    # Zero step/cliff across m=8 -> 9 -> 10 (second difference near zero even at narrow sigma=1.5)
    assert abs((s_rem10 - s_rem9) - (s_rem9 - s_rem8)) < 0.25
    assert abs(s_rem10 - s_rem9) < 2.5

    # 2. Row 3: Real END_002 features & sparse feature support gating
    end_feats = _extract_ridge_features(cards_by_id["END_002"])
    assert end_feats["cost"] == 4.0 and end_feats["attack"] == 4.0 and end_feats["health"] == 3.0
    assert "is_neutral" not in end_feats and "is_loc" not in _RIDGE_WEIGHTS

    # 3. Row 4: WW_825 ("每召唤一条龙") bidirectional synergy (not vetoed by summon-generation regex!)
    assert strat.compute_deck_fit_breakdown("WW_825", ("DRG_M", "DRG_M"), hero_class="DRUID")[1] > 0.5
    assert strat.compute_deck_fit_breakdown("DRG_M", ("WW_825", "WW_825"), hero_class="DRUID")[1] > 0.5

    # 4. Row 5: 4/5 all-spell continuity, 25-card 12 vs 13 minion ratio continuity, clamped & mixed note reconciliation, score cap note
    c4_h = strat.compute_deck_fit_breakdown("TWO_M", ("SPELL_3",) * 4, hero_class="HUNTER")[0]
    c5_h = strat.compute_deck_fit_breakdown("TWO_M", ("SPELL_3",) * 5, hero_class="HUNTER")[0]
    assert c4_h > 0.25 and abs(c5_h - c4_h) < 0.15
    c4_m = strat.compute_deck_fit_breakdown("TWO_M", ("SPELL_3",) * 4, hero_class="MAGE")[0]
    c5_m = strat.compute_deck_fit_breakdown("TWO_M", ("SPELL_3",) * 5, hero_class="MAGE")[0]
    assert c5_m >= c4_m >= 0.0 and abs(c5_m - c4_m) <= 0.35
    r12 = strat.compute_deck_fit_breakdown("TWO_M", ("YETI",) * 12 + ("SPELL_3",) * 13, hero_class="HUNTER")[0]
    r13 = strat.compute_deck_fit_breakdown("TWO_M", ("YETI",) * 13 + ("SPELL_3",) * 12, hero_class="HUNTER")[0]
    assert abs(r13 - r12) < 0.5

    # Clamped +4.0 note reconciliation + mixed synergy/small-structural note reconciliation
    def _sum_notes(ns: list[str]) -> float:
        return sum(float(m.group(1)) for n in ns for m in re.finditer(r"\(([+-]?\d+\.\d+)\)", n))

    cv_w, sy_w, notes_w = strat.compute_deck_fit_breakdown(
        "WW_807", ("BEAST_PAY",) * 3 + ("SPELL_3",) * 22, hero_class="HUNTER"
    )
    assert abs(_sum_notes(notes_w) - (cv_w + sy_w)) < 0.15

    cv_a, sy_a, notes_a = strat.compute_deck_fit_breakdown("TTN_854", ("TOY_809", "TOY_809"), hero_class="PALADIN")
    assert abs(_sum_notes(notes_a) - (cv_a + sy_a)) < 0.15

    cap_snap = parse_hsreplay_arena_payload(
        {
            "data": {
                "ALL": [
                    {"card_id": "YETI", "win_rate": 50.0, "drawn_win_rate": 50.0, "num_games": 5000},
                    {"card_id": "TWO_M", "win_rate": 46.0, "drawn_win_rate": 46.0, "num_games": 5000},
                    {"card_id": "SPELL_3", "win_rate": 54.0, "drawn_win_rate": 54.0, "num_games": 5000},
                    {"card_id": "TOP_CARD", "win_rate": 85.0, "drawn_win_rate": 85.0, "num_games": 5000},
                ],
                "HUNTER": [
                    {"card_id": "TOP_CARD", "win_rate": 85.0, "drawn_win_rate": 85.0, "num_games": 5000},
                ],
            }
        },
        cards_by_id=cards_by_id,
    )
    feed._snapshot = cap_snap
    dec_cap = strat.decide_draft(
        DraftObservation(
            phase="CARD_PICK",
            hero_class="HUNTER",
            drafted_card_ids=("YETI",) * 20,
            candidates=(DraftCandidate(slot=0, card_id="TOP_CARD"),),
        )
    )
    assert dec_cap.evaluations[0].total_score == 99.5
    assert any("总分封顶" in n for n in dec_cap.evaluations[0].fit_notes)

    # 5. Row 6: Alias package tracker length == 4 for both EX1_559 & CORE_EX1_559; missing primary card doesn't steal companion sample_games
    pkg_snap = parse_hsreplay_arena_payload(
        {
            "data": {
                "ALL": [
                    {"card_id": "CS2_029", "win_rate": 46.0, "drawn_win_rate": 46.0, "num_games": 2000, "avg_copies_in_deck": 1.2, "package_key_card_ids": ["CORE_EX1_559"]},
                ]
            }
        },
        cards_by_id=cards_by_id,
    )
    for key_id in ("EX1_559", "CORE_EX1_559"):
        tr = ArenaLogTracker(str(tmp_path), package_lookup=pkg_snap.lookup_package_ids)
        tr.feed_line(f"D 15:00:02.000 Client chooses: 大法师安东尼达斯 ({key_id})")
        assert tr.snapshot()["drafted_cards"] == [key_id, "CS2_029", "CS2_029", "CS2_029"]
    feed._snapshot = pkg_snap
    dec_miss_key = strat.decide_draft(
        DraftObservation(
            phase="LEGENDARY_PACKAGE_PICK",
            hero_class="MAGE",
            candidates=(DraftCandidate(slot=0, card_id="CORE_EX1_559"),),
        )
    )
    assert dec_miss_key.evaluations[0].num_games == 0

    # 6. Row 7: Reversed visible order gives identical REDRAFT_CUT recommendation on tied cards
    tie_snap = parse_hsreplay_arena_payload(
        {
            "data": {
                "ALL": [
                    {"card_id": "YETI", "win_rate": 55.0, "drawn_win_rate": 55.0, "num_games": 1000},
                    {"card_id": "TIE_A", "win_rate": 32.0, "drawn_win_rate": 32.0, "num_games": 500},
                    {"card_id": "TIE_B", "win_rate": 32.0, "drawn_win_rate": 32.0, "num_games": 500},
                ],
                "ROGUE": [
                    {"card_id": "YETI", "win_rate": 55.0, "drawn_win_rate": 55.0, "num_games": 1000},
                    {"card_id": "TIE_A", "win_rate": 32.0, "drawn_win_rate": 32.0, "num_games": 500},
                    {"card_id": "TIE_B", "win_rate": 32.0, "drawn_win_rate": 32.0, "num_games": 500},
                ],
            }
        },
        cards_by_id=cards_by_id,
    )
    feed._snapshot = tie_snap
    tie_deck = ("TIE_A", "TIE_B") + ("YETI",) * 33
    d_fwd = strat.decide_draft(
        DraftObservation(
            phase="REDRAFT_CUT",
            hero_class="ROGUE",
            drafted_card_ids=tie_deck,
            candidates=(DraftCandidate(slot=0, card_id="TIE_A"), DraftCandidate(slot=1, card_id="TIE_B")),
            redraft_cuts_remaining=5,
        )
    )
    d_rev = strat.decide_draft(
        DraftObservation(
            phase="REDRAFT_CUT",
            hero_class="ROGUE",
            drafted_card_ids=tie_deck,
            candidates=(DraftCandidate(slot=0, card_id="TIE_B"), DraftCandidate(slot=1, card_id="TIE_A")),
            redraft_cuts_remaining=5,
        )
    )
    assert d_fwd.chosen_card_id == d_rev.chosen_card_id and d_fwd.cut_card_ids == d_rev.cut_card_ids

    # 7. Row 8: Mage-only status_dict class_tiers matches HERO_PICK + disk-miss barrier race coalesces cleanly
    mo_feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "mo_status.json")
    mo_feed.load_from_payload({"data": {"MAGE": [{"card_id": "CS2_029", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 500}]}})
    assert [t["hero_class"] for t in mo_feed.status_dict(allow_network=False)["class_tiers"]] == ["MAGE"]

    barrier = threading.Barrier(4)
    calls: list[int] = []
    valid_bytes = json.dumps({"data": {"ALL": [{"card_id": "CS2_029", "win_rate": 52.0, "drawn_win_rate": 52.0, "num_games": 100}]}}).encode("utf-8")

    def _mock_fetch(_url: str) -> bytes:
        calls.append(1)
        return valid_bytes

    race_feed = HsReplayArenaStatsFeed(cache_path=tmp_path / "race_barrier.json", fetcher=_mock_fetch)

    def _all_miss() -> None:
        barrier.wait(timeout=5)
        return None

    with patch.object(race_feed, "_try_read_disk_cache", side_effect=_all_miss):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            race_res = list(ex.map(lambda _: race_feed.snapshot(), range(4)))
    assert len(calls) == 1 and all(r is not None for r in race_res) and len({id(r) for r in race_res}) == 1


