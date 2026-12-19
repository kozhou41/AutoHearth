"""End-to-end SDK Web API integration & Electron cold-start packaging smoke tests."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import config
import FSM_action
import web_ui
from hshelm_operator.mcp.gateway import GLOBAL_MCP_COORDINATOR
from hshelm_operator.runtime import sdk_host

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def isolated_web_sdk(tmp_path: Path, monkeypatch):
    cfg_file = tmp_path / "ui_config.json"
    cfg_file.write_text(
        json.dumps({"name": "Tester#1234", "log_root": str(tmp_path)}, ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "CONFIG_PATH", cfg_file)
    monkeypatch.setenv("HSHELM_PLUGINS_DIR", str(tmp_path / "plugins"))
    sdk_host._REGISTRY_SINGLETON = None
    sdk_host._REGISTRY_HOME = None
    old_engine = FSM_action._decision_engine
    old_key = FSM_action._decision_engine_strategy
    FSM_action._decision_engine = None
    FSM_action._decision_engine_strategy = None
    yield tmp_path
    if FSM_action._decision_engine is not None:
        try:
            FSM_action._decision_engine.close()
        except Exception:
            pass
    FSM_action._decision_engine = old_engine
    FSM_action._decision_engine_strategy = old_key
    sdk_host._REGISTRY_SINGLETON = None
    sdk_host._REGISTRY_HOME = None


def test_web_api_plugins_and_mcp_lifecycle(isolated_web_sdk: Path):
    # 1. Overview contains built-in rules & MCP config
    ov = web_ui.api_plugins_overview("127.0.0.1:8765")
    assert ov["ok"] is True
    assert any(r["key"] == "rule:tempo" for r in ov["builtin_rules"])
    assert ov["mcp_hosting"]["mcp_config_json"]["mcpServers"]["hshelm-mcp"]["args"] == [
        "-m",
        "hshelm_operator.mcp.gateway",
    ]

    # 2. Mount local plugin dir and run decision through FSM_action.get_decision_engine
    plugin_dir = isolated_web_sdk / "my_plugin"
    plugin_dir.mkdir()
    (plugin_dir / "hshelm.toml").write_text(
        '[strategy]\nid = "demo.local"\nname = "本地测试策略"\nversion = "0.1.0"\nentrypoint = "strategy:LocalBot"\n',
        encoding="utf-8",
    )
    (plugin_dir / "strategy.py").write_text(
        "from hshelm_protocol import DecisionTrace, GameAction, StrategyProvider\n"
        "class LocalBot(StrategyProvider):\n"
        "    def decide(self, obs):\n"
        "        return DecisionTrace(action=GameAction.end_turn(), winrate=0.77, reason='本地插件收尾')\n",
        encoding="utf-8",
    )

    mounted, code = web_ui.api_plugins_mount_dir({"path": str(plugin_dir), "activate": True}, "127.0.0.1:8765")
    assert code == 200 and mounted["ok"] is True
    assert config.strategy_setting() == "ext:demo.local"

    engine = FSM_action.get_decision_engine("ext:demo.local")
    dummy_state = SimpleNamespace(
        game_num_turns_in_play=3,
        is_my_turn=True,
        is_end=False,
        game_step="MAIN_ACTION",
        log_revision=33,
        my_total_mana=3,
        my_used_mana=0,
        my_temp_mana=0,
        my_last_mana=3,
        my_hand_cards=[],
        my_minions=[],
        my_locations=[],
        oppo_minions=[],
        oppo_locations=[],
        my_hero=SimpleNamespace(entity_id=11, health=30, max_health=30, damage=0, armor=0, attack=0),
        oppo_hero=SimpleNamespace(entity_id=22, health=30, max_health=30, damage=0, armor=0, attack=0),
    )
    actions, score = engine.plan(dummy_state)
    assert len(actions) == 1
    assert abs(score - 0.77) < 1e-6

    # 3. Reload & remove cleanly
    reloaded, code = web_ui.api_plugins_reload({"key": "ext:demo.local"})
    assert code == 200 and reloaded["ok"] is True
    removed, code = web_ui.api_plugins_remove({"key": "ext:demo.local"}, "127.0.0.1:8765")
    assert code == 200 and removed["ok"] is True

    # 4. Zip import API & Zip Slip rejection
    bad_zip = isolated_web_sdk / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../hack.txt", "nope")
    res_bad, code_bad = web_ui.api_plugins_import_zip(
        {"filename": "bad.zip"}, raw_bytes=bad_zip.read_bytes(), host_header="127.0.0.1:8765"
    )
    assert code_bad == 400 and res_bad["ok"] is False

    # 5. MCP config save + wired concede
    saved = web_ui.api_save_mcp_config({"soft_rope_sec": 22, "hard_rope_sec": 9, "record_matches": True})
    assert saved["ok"] is True
    assert config.mcp_hosting_settings()["hard_rope_sec"] == 9.0
    ctl = web_ui.api_mcp_match_control({"op": "concede"})
    assert ctl["ok"] is True and GLOBAL_MCP_COORDINATOR.consume_concede_request() is True


def test_electron_packaging_config_and_cold_start_import_smoke(tmp_path: Path):
    """Prove packaged Electron `runtime-workspace` imports all 4 SDK packages cleanly with ZERO sibling deps."""
    pkg_json = json.loads((REPO_ROOT / "desktop" / "package.json").read_text(encoding="utf-8"))
    extra = pkg_json["build"]["extraResources"]
    assert any(item.get("from") == "../packages" and item.get("to") == "backend/packages" for item in extra)

    # Simulate an isolated packaged runtime-workspace outside the git checkout
    ws = tmp_path / "runtime-workspace"
    ws.mkdir()
    shutil.copy2(REPO_ROOT / "pyproject.toml", ws / "pyproject.toml")
    shutil.copytree(
        REPO_ROOT / "hslegend-arriver",
        ws / "hslegend-arriver",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "logs", "log", "ui_config.json", "plugins"),
    )
    shutil.copytree(
        REPO_ROOT / "packages",
        ws / "packages",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", "bin", "obj", "*.pt", "*.jsonl.zst"),
    )

    # Run Python strictly inside the isolated workspace with clean PYTHONPATH (no REPO_ROOT!)
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("PYTHONPATH", "HSHELM_PROJECT_ROOT", "HSHELM_HOME")
    }
    env["PYTHONUTF8"] = "1"
    probe = (
        "import sys; sys.path.insert(0, 'hslegend-arriver'); "
        "import _srcpath; "
        "import hshelm_protocol, hshelm_operator, hshelm_strategies, hshelm_sim_pilot; "
        "import FSM_action, config, web_ui; "
        "assert 'runtime-workspace' in hshelm_operator.__file__; "
        "assert FSM_action is hshelm_operator.actuator.fsm_action; "
        "print('COLD_START_OK')"
    )
    proc = subprocess.run(
        [sys.executable, "-I", "-c", probe],
        cwd=str(ws),
        env=env,
        capture_output=True,
        text=True,
        timeout=25,
    )
    assert proc.returncode == 0, f"Cold-start failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "COLD_START_OK" in proc.stdout
