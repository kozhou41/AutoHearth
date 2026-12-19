from __future__ import annotations

from engine import state


def test_extract_local_battletag_ignores_trailing_opponent_choices():
    sample = """
D 02:20:57.9765291 GameState.DebugPrintPower() - CREATE_GAME
D 02:20:57.9765291 GameState.DebugPrintGame() - PlayerID=1, PlayerName=UNKNOWN HUMAN PLAYER
D 02:20:57.9765291 GameState.DebugPrintGame() - PlayerID=2, PlayerName=哥的狂鼠贼坑#5367
D 02:20:58.2785924 GameState.DebugPrintEntityChoices() - id=1 Player=心安#5595 TaskList= ChoiceType=MULLIGAN CountMin=0 CountMax=5
D 02:20:58.2785924 GameState.DebugPrintEntityChoices() - id=2 Player=哥的狂鼠贼坑#5367 TaskList= ChoiceType=MULLIGAN CountMin=0 CountMax=3
D 02:21:24.1058381 GameState.SendChoices() - id=2 ChoiceType=MULLIGAN
D 02:22:49.3734909 GameState.DebugPrintEntityChoices() - id=3 Player=心安#5595 TaskList=192 ChoiceType=GENERAL CountMin=1 CountMax=1
D 02:26:27.7446155 GameState.DebugPrintEntityChoices() - id=7 Player=天上皓月#5512 TaskList=613 ChoiceType=GENERAL CountMin=1 CountMax=1
"""
    assert state.extract_local_battletag_from_power_log(sample) == "哥的狂鼠贼坑#5367"


def test_extract_local_battletag_fallback_to_unique_debug_print_game_player():
    sample = """
D 02:30:12.5050759 GameState.DebugPrintPower() - CREATE_GAME
D 02:30:12.5050759 GameState.DebugPrintGame() - PlayerID=1, PlayerName=UNKNOWN HUMAN PLAYER
D 02:30:12.5050759 GameState.DebugPrintGame() - PlayerID=2, PlayerName=哥的狂鼠贼坑#5367
D 02:30:12.6444390 GameState.DebugPrintEntityChoices() - id=1 Player=恶毒的犀牛#58228 TaskList=5 ChoiceType=MULLIGAN CountMin=0 CountMax=5
"""
    assert state.extract_local_battletag_from_power_log(sample) == "哥的狂鼠贼坑#5367"


def test_extract_local_battletag_does_not_guess_when_ambiguous():
    sample = """
D 02:30:12.5050759 GameState.DebugPrintPower() - CREATE_GAME
D 02:30:12.5050759 GameState.DebugPrintGame() - PlayerID=1, PlayerName=玩家甲#1111
D 02:30:12.5050759 GameState.DebugPrintGame() - PlayerID=2, PlayerName=玩家乙#2222
D 02:30:12.6444390 GameState.DebugPrintEntityChoices() - id=1 Player=玩家甲#1111 TaskList=5 ChoiceType=MULLIGAN CountMin=0 CountMax=5
"""
    assert state.extract_local_battletag_from_power_log(sample) == ""
