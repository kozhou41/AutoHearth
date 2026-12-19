"""End-to-end SDK desktop engine integration, portless JSON-RPC stdio, & packaging smoke tests."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from engine import plugins as engine_plugins
from engine import state as engine_state
from hshelm_operator.actuator import fsm_action
from hshelm_operator.perception import config
from hshelm_operator.runtime import sdk_host

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def isolated_engine_sdk(tmp_path: Path, monkeypatch):
    cfg_file = tmp_path / "ui_config.json"
    cfg_file.write_text(
        json.dumps({"name": "Tester#1234", "log_root": str(tmp_path)}, ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "CONFIG_PATH", cfg_file)
    monkeypatch.setattr(engine_state, "CONFIG_PATH", cfg_file)
    monkeypatch.setenv("HSHELM_PLUGINS_DIR", str(tmp_path / "plugins"))
    sdk_host._REGISTRY_SINGLETON = None
    sdk_host._REGISTRY_HOME = None
    old_engine = fsm_action._decision_engine
    old_key = fsm_action._decision_engine_strategy
    fsm_action._decision_engine = None
    fsm_action._decision_engine_strategy = None
    yield tmp_path
    if fsm_action._decision_engine is not None:
        try:
            fsm_action._decision_engine.close()
        except Exception:
            pass
    fsm_action._decision_engine = old_engine
    fsm_action._decision_engine_strategy = old_key
    sdk_host._REGISTRY_SINGLETON = None
    sdk_host._REGISTRY_HOME = None


def test_desktop_engine_plugins_lifecycle_and_no_mcp(isolated_engine_sdk: Path):
    # 1. Overview contains built-in rules and zero MCP hosting fields
    ov = engine_plugins.api_plugins_overview()
    assert ov["ok"] is True
    assert any(r["key"] == "rule:tempo" for r in ov["builtin_rules"])
    assert "mcp_hosting" not in ov

    # 2. Mount local plugin dir and run decision through fsm_action.get_decision_engine
    plugin_dir = isolated_engine_sdk / "my_plugin"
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

    mounted, code = engine_plugins.api_plugins_mount_dir({"path": str(plugin_dir), "activate": True})
    assert code == 200 and mounted["ok"] is True
    assert config.strategy_setting() == "ext:demo.local"

    engine = fsm_action.get_decision_engine("ext:demo.local")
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
    reloaded, code = engine_plugins.api_plugins_reload({"key": "ext:demo.local"})
    assert code == 200 and reloaded["ok"] is True
    removed, code = engine_plugins.api_plugins_remove({"key": "ext:demo.local"})
    assert code == 200 and removed["ok"] is True

    # 4. Zip import API & Zip Slip rejection (supports zero-copy file_path or raw_bytes)
    bad_zip = isolated_engine_sdk / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../hack.txt", "nope")
    res_bad, code_bad = engine_plugins.api_plugins_import_zip({"file_path": str(bad_zip)})
    assert code_bad == 400 and res_bad["ok"] is False


def test_portless_json_rpc_stdio_engine_subprocess(tmp_path: Path):
    """End-to-end proof: desktop/engine/rpc_server.py serves NDJSON over stdio with zero ports."""
    env = dict(os.environ)
    env["HSHELM_HOME"] = str(tmp_path)
    env["HSHELM_PROJECT_ROOT"] = str(REPO_ROOT)
    env["PYTHONUTF8"] = "1"
    proc = subprocess.Popen(
        [sys.executable, str(REPO_ROOT / "desktop" / "engine" / "rpc_server.py"), "--no-autostart"],
        cwd=str(REPO_ROOT),
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        assert proc.stdin is not None and proc.stdout is not None
        ready_line = proc.stdout.readline()
        ready = json.loads(ready_line)
        assert ready["type"] == "ready"
        assert ready["pid"] == proc.pid

        # Send 3 requests concurrently to verify thread-pool dispatch + fd-1 isolation
        requests = [
            {"id": 1, "method": "GET", "path": "/api/version"},
            {"id": 2, "method": "GET", "path": "/api/plugins"},
            {"id": 3, "method": "GET", "path": "/api/status"},
        ]
        for req in requests:
            proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
        proc.stdin.flush()

        responses: dict[int, dict] = {}
        for _ in requests:
            raw = proc.stdout.readline()
            frame = json.loads(raw)
            responses[frame["id"]] = frame

        assert responses[1]["status"] == 200
        assert "version" in responses[1]["data"]

        assert responses[2]["status"] == 200
        builtin_keys = [r["key"] for r in responses[2]["data"]["builtin_rules"]]
        assert {"rule:tempo", "rule:aggro", "rule:control", "rule:midrange"}.issubset(builtin_keys)
        assert "mcp_hosting" not in responses[2]["data"]

        assert responses[3]["status"] == 200
        assert responses[3]["data"]["hotkey_label"] == "Ctrl+Q"

        # Graceful shutdown via priority lane
        proc.stdin.write(json.dumps({"id": 99, "method": "POST", "path": "/api/serve/stop"}) + "\n")
        proc.stdin.flush()
        stop_frame = json.loads(proc.stdout.readline())
        assert stop_frame["id"] == 99 and stop_frame["data"]["ok"] is True
        proc.stdin.close()
        assert proc.wait(timeout=15) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


def test_electron_packaging_config_and_cold_start_import_smoke(tmp_path: Path):
    """Prove packaged Electron `runtime-workspace` imports all 4 SDK packages & desktop/engine cleanly with ZERO `hslegend-arriver`."""
    pkg_json = json.loads((REPO_ROOT / "desktop" / "package.json").read_text(encoding="utf-8"))
    extra = pkg_json["build"]["extraResources"]
    assert any(item.get("from") == "../packages" and item.get("to") == "backend/packages" for item in extra)
    assert any(item.get("from") == "engine" and item.get("to") == "backend/desktop/engine" for item in extra)
    assert not any("hslegend-arriver" in str(item.get("from", "")) for item in extra)
    assert not (REPO_ROOT / "hslegend-arriver").exists()
    assert not (REPO_ROOT / "HearthPilot").exists()

    # Simulate an isolated packaged runtime-workspace outside the git checkout
    ws = tmp_path / "runtime-workspace"
    ws.mkdir()
    shutil.copy2(REPO_ROOT / "pyproject.toml", ws / "pyproject.toml")
    shutil.copytree(
        REPO_ROOT / "desktop" / "engine",
        ws / "desktop" / "engine",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    shutil.copytree(
        REPO_ROOT / "packages",
        ws / "packages",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", "bin", "obj", "*.pt", "*.jsonl.zst"),
    )

    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("PYTHONPATH", "HSHELM_PROJECT_ROOT", "HSHELM_HOME", "HSHELM_PILOT_DIR")
    }
    env["PYTHONUTF8"] = "1"
    env["HSHELM_PROJECT_ROOT"] = str(ws)
    env["HSHELM_HOME"] = str(ws)
    probe = (
        "import sys; sys.path.insert(0, 'desktop'); "
        "from engine import rpc_server, plugins, state, system; "
        "import hshelm_protocol, hshelm_operator, hshelm_strategies, hshelm_sim_pilot; "
        "from hshelm_operator.paths import resolve_cards_json_path; "
        "assert 'runtime-workspace' in hshelm_operator.__file__, hshelm_operator.__file__; "
        "assert resolve_cards_json_path().is_file(); "
        "assert any(r['key'] == 'rule:tempo' for r in plugins.api_plugins_overview()['builtin_rules']); "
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
