"""以 CEF 调试端口或普通方式拉起炉石盒子（HSAng.exe），供 Windows 盒子模式使用。

移植自 HSLegendArriver `src/box_api/launcher.py`，并扩展支持：
- `盒子 DOM` 模式：通过 `--remote-debugging-port=9222` 启动或重启 HSAng.exe 并等待端口就绪。
- `盒子 OCR` 模式：若未运行则直接拉起 HSAng.exe（已在运行则直接返回 already）。
- `box_runtime_status()`：供 Web 控制台展示实时运行状态与 9222 CDP 端口状态。
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

DEFAULT_PORT = 9222
PROCESS_NAME = "HSAng.exe"
STARTUP_TIMEOUT_SECONDS = 30.0
KILL_TIMEOUT_SECONDS = 6.0
PORT_GRACE_SECONDS = 25.0
_ENSURE_LOCK = threading.Lock()
ENSURE_LOCK_TIMEOUT_SECONDS = 60.0
RETRYABLE_ACTIONS = ("error", "spawn_failed", "port_timeout")

_EXE_CANDIDATES = (
    r"C:\炉石传说盒子\HSAng.exe",
    r"D:\炉石传说盒子\HSAng.exe",
    r"C:\Program Files\炉石传说盒子\HSAng.exe",
    r"C:\Program Files (x86)\炉石传说盒子\HSAng.exe",
)
_UNINSTALL_KEYS = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
    r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
)
_UNINSTALL_HINTS = ("炉石传说盒子", "Hearthstone Tracker Box", "HearthstoneLegendBox")


def _port_alive(port: int, host: str = "127.0.0.1", timeout: float = 0.3) -> bool:
    """探测 CDP HTTP 端点（显式绕过系统代理，否则 Clash 之类会吞掉 127.0.0.1）。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://{host}:{int(port)}/json/version", timeout=timeout) as response:
            return int(getattr(response, "status", 200)) == 200
    except Exception:
        return False


def _registry_candidates() -> list[str]:
    """从卸载注册表里找盒子安装目录。"""
    try:
        import winreg
    except ImportError:
        return []

    found: list[str] = []
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for sub in _UNINSTALL_KEYS:
            try:
                with winreg.OpenKey(root, sub) as parent:
                    for index in range(winreg.QueryInfoKey(parent)[0]):
                        try:
                            name = winreg.EnumKey(parent, index)
                            with winreg.OpenKey(parent, name) as entry:
                                label = str(winreg.QueryValueEx(entry, "DisplayName")[0])
                                if not any(hint in label for hint in _UNINSTALL_HINTS):
                                    continue
                                install = str(winreg.QueryValueEx(entry, "InstallLocation")[0]).strip()
                                if install:
                                    found.append(os.path.join(install, "HSAng.exe"))
                        except OSError:
                            continue
            except OSError:
                continue
    return found


def find_box_executable(explicit: str = "") -> str:
    """按 显式路径 -> HS_BOX_EXE -> 常见路径 -> 注册表 的顺序找 HSAng.exe。"""
    candidates: list[str] = []
    for value in (explicit, os.environ.get("HS_BOX_EXE", "")):
        value = (value or "").strip()
        if value:
            candidates.append(value)
    candidates.extend(_EXE_CANDIDATES)
    candidates.extend(_registry_candidates())
    for candidate in candidates:
        try:
            if Path(candidate).is_file():
                return str(Path(candidate))
        except OSError:
            continue
    return ""


def _box_processes() -> list:
    """枚举正在运行的 HSAng.exe（psutil 不可用时视为没在跑）。"""
    try:
        import psutil
    except ImportError:
        return []

    processes = []
    for proc in psutil.process_iter(["name"]):
        try:
            if str(proc.info.get("name") or "").lower() == PROCESS_NAME.lower():
                processes.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return processes


def _terminate(proc) -> None:
    """杀掉盒子及其 CEF 子进程。"""
    try:
        for child in proc.children(recursive=True):
            try:
                child.kill()
            except Exception:
                child.terminate()
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        proc.terminate()


def _spawn_elevated(exe_path: str, port: int | None = None) -> None:
    """Windows 按需 UAC 提权启动盒子（使用 UTF-16LE EncodedCommand 保证中文路径与 --remote-debugging-port 参数可靠透传）。"""
    import base64
    import ctypes

    cwd = str(Path(exe_path).parent)
    exe_ps = exe_path.replace("'", "''")
    cwd_ps = cwd.replace("'", "''")
    if port is not None:
        ps_script = (
            f"Start-Process -FilePath '{exe_ps}' -WorkingDirectory '{cwd_ps}' "
            f"-ArgumentList '--remote-debugging-port={int(port)}'"
        )
    else:
        ps_script = f"Start-Process -FilePath '{exe_ps}' -WorkingDirectory '{cwd_ps}'"
    encoded = base64.b64encode(ps_script.encode("utf-16-le")).decode("ascii")
    ret = ctypes.windll.shell32.ShellExecuteW(
        None,
        "runas",
        "powershell.exe",
        f"-NoProfile -WindowStyle Hidden -EncodedCommand {encoded}",
        cwd,
        0,
    )
    if int(ret) <= 32:
        raise PermissionError(f"USER_CANCELLED_UAC (ShellExecuteW={ret})")


def _restart_elevated(exe_path: str, port: int | None = None) -> None:
    """单次按需 UAC 提权结束旧 HSAng.exe 及其子进程并拉起新实例（UTF-16LE EncodedCommand 防中文路径乱码）。"""
    import base64
    import ctypes

    cwd = str(Path(exe_path).parent)
    exe_ps = exe_path.replace("'", "''")
    cwd_ps = cwd.replace("'", "''")
    proc_stem = Path(PROCESS_NAME).stem.replace("'", "''")
    if port is not None:
        start_stmt = (
            f"Start-Process -FilePath '{exe_ps}' -WorkingDirectory '{cwd_ps}' "
            f"-ArgumentList '--remote-debugging-port={int(port)}'"
        )
    else:
        start_stmt = f"Start-Process -FilePath '{exe_ps}' -WorkingDirectory '{cwd_ps}'"
    ps_script = (
        f"Get-Process '{proc_stem}*' -ErrorAction SilentlyContinue | "
        "Stop-Process -Force -ErrorAction SilentlyContinue; "
        "Start-Sleep -Seconds 2; "
        + start_stmt
    )
    encoded = base64.b64encode(ps_script.encode("utf-16-le")).decode("ascii")
    ret = ctypes.windll.shell32.ShellExecuteW(
        None,
        "runas",
        "powershell.exe",
        f"-NoProfile -WindowStyle Hidden -EncodedCommand {encoded}",
        cwd,
        0,
    )
    if int(ret) <= 32:
        raise PermissionError(f"USER_CANCELLED_UAC (ShellExecuteW={ret})")


def _spawn(exe_path: str, port: int | None = None) -> None:
    """启动盒子；DETACHED_PROCESS 让它脱离自动化进程，脚本退出后盒子继续留着。
    Windows 标准权限遇到 WinError 740（目标要求提权）时自动走按需 UAC（ShellExecuteW runas）。
    """
    flags = int(getattr(subprocess, "DETACHED_PROCESS", 0))
    flags |= int(getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    cmd = [exe_path]
    if port is not None:
        cmd.append(f"--remote-debugging-port={int(port)}")
    try:
        subprocess.Popen(
            cmd,
            cwd=str(Path(exe_path).parent),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=flags,
        )
    except OSError as exc:
        if os.name == "nt" and getattr(exc, "winerror", None) == 740:
            _spawn_elevated(exe_path, port)
            return
        raise


def _result(ok: bool, action: str, message: str, **extra) -> dict:
    out = {"ok": bool(ok), "action": action, "message": message}
    out.update(extra)
    return out


def _procs_have_debug_port(procs, port: int):
    target_flag = f"--remote-debugging-port={int(port)}"
    port_text = str(int(port))
    saw_unknown = False
    for proc in procs:
        cmdline_fn = getattr(proc, "cmdline", None)
        if not callable(cmdline_fn):
            saw_unknown = True
            continue
        try:
            args = list(cmdline_fn() or ())
        except Exception:
            saw_unknown = True
            continue
        for idx, arg in enumerate(args):
            text = str(arg or "").strip()
            if text == target_flag:
                return True
            if text == "--remote-debugging-port" and idx + 1 < len(args):
                if str(args[idx + 1] or "").strip() == port_text:
                    return True
    return None if saw_unknown else False


def box_runtime_status(*, port: int = DEFAULT_PORT, exe: str = "") -> dict:
    """轻量查询炉石盒子运行状态、CDP 端口连通性与可执行文件路径。"""
    procs = _box_processes()
    running = bool(procs)
    cdp_ready = _port_alive(port, timeout=0.25) if running else False
    exe_path = find_box_executable(exe)
    return {
        "running": running,
        "cdp_ready": cdp_ready,
        "port": int(port),
        "exe_path": exe_path,
    }


def launch_box_for_mode(
    mode: str = "dom",
    *,
    port: int = DEFAULT_PORT,
    exe: str = "",
    restart_if_running: bool = True,
    force_restart: bool = False,
    startup_timeout: float = 25.0,
    grace_timeout: float = 6.0,
    clock=time.monotonic,
    sleep=time.sleep,
    port_alive=None,
    find_exe=None,
    running_processes=None,
    spawn=None,
    terminate=None,
) -> dict:
    """按选定盒子模式（`dom` 或 `ocr`）启动炉石盒子，永不抛异常。"""
    norm_mode = str(mode or "dom").strip().lower()
    if norm_mode == "ocr":
        if not _ENSURE_LOCK.acquire(timeout=ENSURE_LOCK_TIMEOUT_SECONDS):
            return _result(False, "busy", "另一次盒子启动操作尚未结束，请稍后再试。")
        try:
            procs = list((running_processes or _box_processes)())
            exe_path = (find_exe or find_box_executable)(exe)
            is_hung = False
            if procs and running_processes is None:
                try:
                    from hshelm_strategies.hsbox.box_api.health import box_health

                    is_hung = box_health(force=True) == "hung"
                except Exception:
                    is_hung = False
            should_restart = bool(procs and (force_restart or (restart_if_running and is_hung)))
            if procs and not should_restart:
                return _result(
                    True,
                    "already",
                    "炉石盒子已在运行中，请确认左侧推荐面板已展开。",
                    exe_path=exe_path,
                )
            if not exe_path:
                return _result(
                    False,
                    "missing_exe",
                    "未找到炉石盒子（HSAng.exe），请先安装网易炉石传说盒子或设置环境变量 HS_BOX_EXE。",
                    exe_path="",
                )
            restarted = False
            spawned_via_elevated_restart = False
            if procs and should_restart:
                for proc in procs:
                    try:
                        (terminate or _terminate)(proc)
                    except Exception:
                        pass
                deadline = clock() + KILL_TIMEOUT_SECONDS
                remaining = procs
                while remaining and clock() < deadline:
                    sleep(0.25)
                    try:
                        remaining = list((running_processes or _box_processes)())
                    except Exception:
                        remaining = []
                restarted = True
                if remaining and os.name == "nt" and spawn is None and terminate is None:
                    try:
                        _restart_elevated(exe_path, None)
                        spawned_via_elevated_restart = True
                    except PermissionError:
                        return _result(
                            False,
                            "need_elevation",
                            "已取消管理员授权，未能重启正在以管理员身份运行的炉石盒子。",
                            exe_path=exe_path,
                            need_elevation=True,
                        )
            if not spawned_via_elevated_restart:
                try:
                    (spawn or _spawn)(exe_path, None)
                except PermissionError:
                    return _result(
                        False,
                        "need_elevation",
                        "已取消管理员授权，未能启动炉石盒子（HSAng.exe 需要按需提权）。",
                        exe_path=exe_path,
                        need_elevation=True,
                    )
                except Exception as exc:
                    if getattr(exc, "winerror", None) == 740 or "740" in str(exc):
                        return _result(
                            False,
                            "need_elevation",
                            "启动炉石盒子（HSAng.exe）需要管理员权限（WinError 740），请允许按需提权或以管理员身份重启炉石星舵。",
                            exe_path=exe_path,
                            need_elevation=True,
                        )
                    return _result(
                        False,
                        "spawn_failed",
                        f"启动炉石盒子失败：{type(exc).__name__}: {exc}",
                        exe_path=exe_path,
                    )
            verb = "重启" if restarted else "启动"
            return _result(
                True,
                "restarted" if restarted else "launched",
                f"已{verb}炉石盒子（OCR 模式）：{exe_path}",
                exe_path=exe_path,
            )
        except Exception as exc:
            return _result(False, "error", f"启动炉石盒子异常：{type(exc).__name__}: {exc}")
        finally:
            _ENSURE_LOCK.release()

    return ensure_box_debug(
        port=port,
        exe=exe,
        auto_start=True,
        restart_if_running=restart_if_running,
        startup_timeout=startup_timeout,
        grace_timeout=grace_timeout,
        clock=clock,
        sleep=sleep,
        port_alive=port_alive,
        find_exe=find_exe,
        running_processes=running_processes,
        spawn=spawn,
        terminate=terminate,
    )


def ensure_box_debug(
    *,
    port: int = DEFAULT_PORT,
    exe: str = "",
    auto_start: bool = True,
    restart_if_running: bool = True,
    startup_timeout: float = STARTUP_TIMEOUT_SECONDS,
    grace_timeout: float = PORT_GRACE_SECONDS,
    clock=time.monotonic,
    sleep=time.sleep,
    port_alive=None,
    find_exe=None,
    running_processes=None,
    spawn=None,
    terminate=None,
) -> dict:
    """确保盒子的 CDP 调试端口可用；返回 {ok, action, message}，永不抛异常。"""
    if not _ENSURE_LOCK.acquire(timeout=ENSURE_LOCK_TIMEOUT_SECONDS):
        return _result(
            False,
            "busy",
            "另一次盒子启动检查还没结束，本次先跳过；端口就绪后下一次检查会直接得到「已在监听」。",
        )
    try:
        return _ensure_box_debug(
            port=port,
            exe=exe,
            auto_start=auto_start,
            restart_if_running=restart_if_running,
            startup_timeout=startup_timeout,
            grace_timeout=grace_timeout,
            clock=clock,
            sleep=sleep,
            port_alive=port_alive,
            find_exe=find_exe,
            running_processes=running_processes,
            spawn=spawn,
            terminate=terminate,
        )
    except Exception as exc:
        return _result(False, "error", f"准备盒子调试端口时出错：{type(exc).__name__}: {exc}")
    finally:
        _ENSURE_LOCK.release()


def _ensure_box_debug(
    *,
    port,
    exe,
    auto_start,
    restart_if_running,
    startup_timeout,
    grace_timeout,
    clock,
    sleep,
    port_alive,
    find_exe,
    running_processes,
    spawn,
    terminate,
) -> dict:
    alive = port_alive or _port_alive
    exe_path = (find_exe or find_box_executable)(exe)
    if alive(port):
        return _result(True, "already", f"炉石盒子调试端口 {port} 已就绪，无需重复启动。", exe_path=exe_path)

    if not auto_start:
        return _result(
            False,
            "skipped",
            f"调试端口 {port} 未监听，且未开启自动启动盒子。",
            exe_path=exe_path,
        )

    if not exe_path:
        return _result(
            False,
            "missing_exe",
            "未找到炉石盒子（HSAng.exe），请先安装网易炉石传说盒子或设置环境变量 HS_BOX_EXE。",
            exe_path="",
        )

    procs = list((running_processes or _box_processes)())
    restarted = False
    spawned_via_elevated_restart = False
    if procs:
        if not restart_if_running:
            return _result(
                False,
                "needs_restart",
                f"盒子已在运行但未开启调试端口（{port}），请先完全退出盒子后再点击「启动盒子」。",
                exe_path=exe_path,
            )
        has_debug_flag = _procs_have_debug_port(procs, port)
        if has_debug_flag is not False and float(grace_timeout) > 0:
            grace_deadline = clock() + float(grace_timeout)
            while not alive(port) and clock() < grace_deadline:
                sleep(0.5)
            if alive(port):
                return _result(
                    True,
                    "already",
                    f"调试端口 {port} 已恢复监听，无需重启盒子。",
                    exe_path=exe_path,
                )
        for proc in procs:
            try:
                (terminate or _terminate)(proc)
            except Exception:
                pass
        deadline = clock() + KILL_TIMEOUT_SECONDS
        remaining = procs
        while remaining and clock() < deadline:
            sleep(0.25)
            try:
                remaining = list((running_processes or _box_processes)())
            except Exception:
                remaining = []
        restarted = True
        if remaining and os.name == "nt" and spawn is None and terminate is None:
            try:
                _restart_elevated(exe_path, port)
                spawned_via_elevated_restart = True
            except PermissionError:
                return _result(
                    False,
                    "need_elevation",
                    f"已取消管理员授权，未能重启炉石盒子并开启 DOM 调试端口 {port}。",
                    exe_path=exe_path,
                    need_elevation=True,
                )

    if not spawned_via_elevated_restart:
        try:
            (spawn or _spawn)(exe_path, port)
        except PermissionError:
            return _result(
                False,
                "need_elevation",
                f"已取消管理员授权，未能启动 HSAng.exe --remote-debugging-port={int(port)}。",
                exe_path=exe_path,
                need_elevation=True,
            )
        except Exception as exc:
            if getattr(exc, "winerror", None) == 740 or "740" in str(exc):
                return _result(
                    False,
                    "need_elevation",
                    "启动 HSAng.exe 需要管理员权限（WinError 740）：请允许按需 UAC 提权或以管理员身份重启炉石星舵。",
                    exe_path=exe_path,
                    need_elevation=True,
                )
            return _result(
                False,
                "spawn_failed",
                f"启动 HSAng.exe 失败：{type(exc).__name__}: {exc}",
                exe_path=exe_path,
            )

    deadline = clock() + max(0.5, float(startup_timeout))
    while clock() < deadline:
        try:
            if alive(port):
                break
        except Exception:
            pass
        sleep(0.25)

    try:
        ready = bool(alive(port))
    except Exception:
        ready = False

    if ready:
        verb = "重启" if restarted else "启动"
        return _result(
            True,
            "restarted" if restarted else "launched",
            f"已{verb}炉石盒子并开启 DOM 调试端口 {port}。",
            exe_path=exe_path,
        )
    return _result(
        False,
        "port_timeout",
        f"已启动 HSAng.exe，但 {startup_timeout:g} 秒内调试端口 {port} 未就绪："
        "若盒子的精简模式不支持调试端口，可切换为「盒子 OCR」模式。",
        exe_path=exe_path,
    )
