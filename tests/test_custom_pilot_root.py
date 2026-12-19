from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for cand in (
    ROOT / "desktop",
    ROOT / "packages" / "hshelm-protocol" / "src",
    ROOT / "packages" / "hshelm-operator" / "src",
    ROOT / "packages" / "hshelm-strategies" / "src",
    ROOT / "packages" / "hshelm-sim-pilot" / "src",
):
    s = str(cand)
    if cand.is_dir() and s not in sys.path:
        sys.path.insert(0, s)

from engine import settings, state  # noqa: E402
from hshelm_operator.perception import config as cfg_mod  # noqa: E402


def _make_fake_fork(root: Path) -> Path:
    exp = root / "exp"
    (exp / "bin" / "Release" / "net10.0").mkdir(parents=True, exist_ok=True)
    (root / "checkpoints").mkdir(parents=True, exist_ok=True)
    (exp / "autostone_advisor_bridge.py").write_text("# stub bridge\n", encoding="utf-8")
    (exp / "bin" / "Release" / "net10.0" / "Experiment.dll").write_bytes(b"MZstub")
    (exp / "standard-decks-v3722.json").write_text("{}", encoding="utf-8")
    (root / "checkpoints" / "zhuchude.pt").write_bytes(b"PT" * 1024)
    return root


def test_custom_pilot_root_validation_and_switch_reset(tmp_path, monkeypatch):
    cfg_path = tmp_path / "ui_config.json"
    cfg_path.write_text(
        json.dumps(
            {
                "hearthpilot": {
                    "pilot_root": "",
                    "checkpoint": "data/hearthpilot_training/runs/old/final.pt",
                    "device": "auto",
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(cfg_mod, "CONFIG_PATH", cfg_path)
    monkeypatch.setattr(state, "CONFIG_PATH", cfg_path)
    monkeypatch.setattr(cfg_mod, "_UI_CONFIG_CACHE", None)

    # 1. Invalid / missing directory rejected with friendly error
    bad_missing = settings.api_save_hearthpilot({"pilot_root": str(tmp_path / "does_not_exist")})
    assert bad_missing["ok"] is False
    assert "不存在" in bad_missing["error"]

    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()
    bad_structure = settings.api_save_hearthpilot({"pilot_root": str(empty_dir)})
    assert bad_structure["ok"] is False
    assert "autostone_advisor_bridge.py" in bad_structure["error"]

    # 2. Valid modded fork switches cleanly, discovers zhuchude.pt, and resets stale checkpoint
    fork_dir = _make_fake_fork(tmp_path / "hstf_fork")
    res = settings.api_save_hearthpilot({"pilot_root": str(fork_dir)})
    assert res["ok"] is True
    assert res["config"]["pilot_root"] == str(fork_dir.resolve())
    assert res["config"]["checkpoint"] == ""
    assert res["environment"]["is_custom_pilot_root"] is True
    assert "zhuchude.pt" in res["environment"]["checkpoints"]
    assert "自定义引擎就绪" in res["environment"]["summary"] or "dotnet" in res["environment"]["summary"]

    # 3. Switching back to "" restores built-in official HearthPilot
    revert = settings.api_save_hearthpilot({"pilot_root": ""})
    assert revert["ok"] is True
    assert revert["config"]["pilot_root"] == ""
    assert revert["environment"]["is_custom_pilot_root"] is False
