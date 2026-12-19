from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("env_bootstrap", ROOT / "scripts" / "env_bootstrap.py")
assert SPEC and SPEC.loader
env_bootstrap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(env_bootstrap)


def test_is_windows_store_alias():
    assert env_bootstrap._is_windows_store_alias(
        r"C:\Users\Demo\AppData\Local\Microsoft\WindowsApps\python.exe"
    )
    assert env_bootstrap._is_windows_store_alias(
        "c:/users/demo/appdata/local/microsoft/windowsapps/python3.exe"
    )
    assert not env_bootstrap._is_windows_store_alias(
        r"C:\Users\Demo\AppData\Local\Programs\Python\Python312\python.exe"
    )
    assert not env_bootstrap._is_windows_store_alias("/opt/homebrew/bin/python3")


def test_find_usable_python_prefers_real_executable_over_windowsapps(monkeypatch, tmp_path):
    fake_store = r"C:\Users\Demo\AppData\Local\Microsoft\WindowsApps\python3.exe"
    real_py = tmp_path / "python3"
    real_py.write_text("#!/bin/sh\n", encoding="utf-8")

    monkeypatch.setattr(env_bootstrap.sys, "executable", str(real_py))
    monkeypatch.setattr(env_bootstrap.shutil, "which", lambda name, path=None: fake_store)

    picked = env_bootstrap._find_usable_python({"PATH": ""})
    assert picked == str(real_py)


def test_find_usable_python_skips_windowsapps_when_sys_executable_is_alias(monkeypatch):
    fake_store = r"C:\Users\Demo\AppData\Local\Microsoft\WindowsApps\python.exe"
    monkeypatch.setattr(env_bootstrap.sys, "executable", fake_store)
    monkeypatch.setattr(env_bootstrap.shutil, "which", lambda name, path=None: fake_store)

    assert env_bootstrap._find_usable_python({"PATH": ""}) is None


def test_detect_windows_nvidia_gpu_parses_nvidia_smi(monkeypatch, tmp_path):
    fake_smi = tmp_path / "nvidia-smi.exe"
    fake_smi.write_text("", encoding="utf-8")
    monkeypatch.setattr(env_bootstrap, "IS_WIN", True)
    monkeypatch.setattr(env_bootstrap.shutil, "which", lambda name, path=None: str(fake_smi))

    class DummyProc:
        returncode = 0
        stdout = "NVIDIA GeForce GTX 1660 SUPER, 560.94\n"

    monkeypatch.setattr(env_bootstrap.subprocess, "run", lambda *a, **kw: DummyProc())
    info = env_bootstrap.detect_windows_nvidia_gpu({"PATH": ""})
    assert info == {
        "available": True,
        "gpu_name": "NVIDIA GeForce GTX 1660 SUPER",
        "driver_version": "560.94",
    }


def test_install_windows_cuda_torch_uses_cu124_index(monkeypatch, tmp_path):
    fake_py = tmp_path / ".venv" / "Scripts" / "python.exe"
    fake_py.parent.mkdir(parents=True)
    fake_py.write_text("", encoding="utf-8")

    monkeypatch.setattr(env_bootstrap, "IS_WIN", True)
    monkeypatch.setattr(env_bootstrap, "find_venv_python", lambda root: fake_py)
    monkeypatch.setattr(
        env_bootstrap,
        "detect_windows_nvidia_gpu",
        lambda env=None: {"available": True, "gpu_name": "RTX 4060", "driver_version": "560.94"},
    )
    states = iter([
        (True, True, "ok", "cpu", {"cuda_version": "", "cuda_available": False}),
        (True, True, "ok", "cuda", {"cuda_version": "12.4", "cuda_available": True}),
    ])
    monkeypatch.setattr(env_bootstrap, "_check_venv_packages", lambda *a, **kw: next(states))

    cmds = []

    def fake_stream(cmd, **kw):
        cmds.append(cmd)
        return 0

    monkeypatch.setattr(env_bootstrap, "_stream_command", fake_stream)
    logs = []
    ok = env_bootstrap.install_windows_cuda_torch(
        uv_bin="uv.exe",
        project_root=tmp_path,
        mirror_cfg=env_bootstrap.MIRROR_SOURCES["tuna"],
        env={},
        emit=logs.append,
    )
    assert ok is True
    assert len(cmds) == 1
    assert "--reinstall-package" in cmds[0]
    assert env_bootstrap.PYTORCH_CUDA_INDEX_MIRROR in cmds[0]
    assert "--extra-index-url" not in cmds[0]


def test_run_bootstrap_install_never_upgrades_cuda_automatically(monkeypatch, tmp_path):
    monkeypatch.setattr(env_bootstrap, "IS_WIN", True)
    monkeypatch.setattr(env_bootstrap, "_install_uv_if_missing", lambda **kw: "uv.exe")
    monkeypatch.setattr(env_bootstrap, "find_venv_python", lambda root: tmp_path / ".venv" / "Scripts" / "python.exe")
    monkeypatch.setattr(
        env_bootstrap,
        "_check_venv_packages",
        lambda root, venv_py, env: (True, True, "op ok", "pilot cpu", {"cuda_version": "", "cuda_available": False}),
    )
    cuda_called = []
    monkeypatch.setattr(
        env_bootstrap,
        "install_windows_cuda_torch",
        lambda **kw: cuda_called.append(True) or True,
    )
    monkeypatch.setattr(env_bootstrap, "_install_dotnet10_if_needed", lambda **kw: "dotnet.exe")
    monkeypatch.setattr(env_bootstrap, "_build_and_verify_simulator", lambda **kw: None)
    monkeypatch.setattr(env_bootstrap, "_download_checkpoint_if_missing", lambda **kw: None)
    monkeypatch.setattr(env_bootstrap, "_provision_hearthstone_log_config", lambda **kw: None)
    monkeypatch.setattr(env_bootstrap, "probe_environment", lambda root: {"ok": True, "ready": True, "pilot_ready": True})

    res = env_bootstrap.run_bootstrap_install(project_root=tmp_path, include_pilot=True, emit=lambda _: None)
    assert res["pilot_ready"] is True
    assert cuda_called == []
