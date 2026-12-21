"""Rewind entity identity regressions using synthetic GameState events."""

from types import SimpleNamespace

import pytest

from hshelm_sim_pilot.planner import HearthPilotPlanner


@pytest.mark.parametrize("separate_play_block", [True, False])
def test_rewind_reused_entity_does_not_revert_to_old_choice_card(separate_play_block):
    planner = HearthPilotPlanner(client=SimpleNamespace(), respect_wall_timers=False)
    power = "D 12:00:00.0000000 GameState.DebugPrintPower() - "
    choices = "D 12:00:00.0000000 GameState.DebugPrintEntityChoices() - "
    old = "[entityName=Old id=168 zone=HAND zonePos=1 cardId=CORE_GIL_622 player=1]"
    planner.feed_lines([power + "CREATE_GAME"])
    tracker = planner._tracker
    tracker.local_player_id = 1
    planner.feed_lines([
        power + "BLOCK_START BlockType=GAME_RESET Entity=12",
        power + "RESET_GAME",
    ])
    if separate_play_block:
        planner.feed_lines([power + "BLOCK_END", power + "BLOCK_START BlockType=PLAY Entity=12"])
    planner.feed_lines([
        power + f"FULL_ENTITY - Updating {old} CardID=FIR_908",
        power + "    tag=ZONE value=SETASIDE",
        power + "BLOCK_END",
        choices + "id=10 Player=Player1 TaskList=20 ChoiceType=GENERAL CountMin=1 CountMax=1",
        choices + f"Entities[0]={old}",
    ])
    assert tracker.entities[168].card_id == "FIR_908"
    assert tracker.pending_choice["entities"] == [(168, "FIR_908")]

    # A later choice may legitimately use the same reference.
    planner.feed_lines([
        "D 12:00:01.0000000 GameState.SendChoices() - id=10 ChoiceType=GENERAL",
        choices + "id=11 Player=Player1 TaskList=21 ChoiceType=GENERAL CountMin=1 CountMax=1",
        choices + f"Entities[0]={old}",
    ])
    assert tracker.entities[168].card_id == "CORE_GIL_622"
