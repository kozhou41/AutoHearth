"""Optional Windows CUDA acceleration for the packaged interpreter & dev venv.

Never modifies the bundled CPU install: CUDA PyTorch is isolated in `<root>/data/cuda/<variant>`
and activated on startup only after a real GPU matmul smoke test passes.

Issue #15 compatibility:
- Automatically selects CUDA 13.2 (`cu132`), CUDA 12.8 (`cu128`), or CUDA 12.4 (`cu124`) based on
  NVIDIA driver version and GPU compute capability (including RTX 50 series Blackwell `sm_120`).
- Runs a real GPU tensor matmul smoke test after install and before forcing `device="cuda"` hot-reload.
- Preserves any previously verified working CUDA variant under `data/cuda/` across app upgrades.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

TORCH = "2.15.0"
_CU132_VARIANT = f"torch-{TORCH}-cu132-cp312"
_CU132_WHEEL = (
    f"https://download-r2.pytorch.org/whl/cu132/torch-{TORCH}%2Bcu132-cp312-cp312-win_amd64.whl"
    "#sha256=14424b1514fc10a8a2352710234869c9af86a9223b582c3767b7512ec038f979"
)

CUDA_INDEXES = {
    "cu128": [
        "https://mirrors.nju.edu.cn/pytorch/whl/cu128",
        "https://download.pytorch.org/whl/cu128",
    ],
    "cu124": [
        "https://mirrors.nju.edu.cn/pytorch/whl/cu124",
        "https://download.pytorch.org/whl/cu124",
    ],
}

_SMOKE_CODE = (
    "import sys\n"
    "if len(sys.argv) > 1 and sys.argv[1]:\n"
    "    sys.path.insert(0, sys.argv[1])\n"
    "import torch\n"
    "assert torch.version.cuda, 'CPU_ONLY_TORCH'\n"
    "assert torch.cuda.is_available(), 'CUDA_NOT_AVAILABLE'\n"
    "a = torch.ones((4, 4), device='cuda', dtype=torch.float32)\n"
    "b = torch.ones((4, 4), device='cuda', dtype=torch.float32)\n"
    "val = float((a @ b).sum().item())\n"
    "torch.cuda.synchronize()\n"
    "assert abs(val - 64.0) < 1e-3, f'MATMUL_BAD:{val}'\n"
    "print(f'OK:{torch.__version__}:{torch.version.cuda}:{torch.cuda.get_device_name(0)}')\n"
)


def _parse_driver_major(driver_version: str) -> int:
    m = re.match(r"^\s*(\d+)", str(driver_version or ""))
    return int(m.group(1)) if m else 0


def _parse_compute_cap(compute_cap: str) -> tuple[int, int]:
    m = re.match(r"^\s*(\d+)\.(\d+)", str(compute_cap or ""))
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def is_blackwell_gpu(gpu_name: str, compute_cap: str = "") -> bool:
    major, _minor = _parse_compute_cap(compute_cap)
    if major >= 12:
        return True
    upper = str(gpu_name or "").upper()
    return bool(re.search(r"\bRTX\s*50\d{2}\b", upper) or "BLACKWELL" in upper)


def probe_nvidia_gpu_details() -> dict[str, Any]:
    """Query NVIDIA GPU name, driver version, and compute capability via nvidia-smi."""
    if sys.platform != "win32":
        return {"available": False, "gpu_name": "", "driver_version": "", "compute_cap": "", "driver_major": 0}
    sys_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    candidates = [
        shutil.which("nvidia-smi"),
        str(sys_root / "System32" / "nvidia-smi.exe"),
        r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe",
    ]
    nvsmi = next((c for c in candidates if c and Path(c).is_file()), None)
    if not nvsmi:
        return {"available": False, "gpu_name": "", "driver_version": "", "compute_cap": "", "driver_major": 0}
    try:
        proc = subprocess.run(
            [nvsmi, "--query-gpu=name,driver_version,compute_cap", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0:
            for line in (proc.stdout or "").splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = [p.strip() for p in line.split(",")]
                name = parts[0] if len(parts) > 0 else ""
                driver = parts[1] if len(parts) > 1 else ""
                cap = parts[2] if len(parts) > 2 else ""
                if name:
                    return {
                        "available": True,
                        "gpu_name": name,
                        "driver_version": driver,
                        "compute_cap": cap,
                        "driver_major": _parse_driver_major(driver),
                    }
    except Exception:
        pass
    return {"available": False, "gpu_name": "", "driver_version": "", "compute_cap": "", "driver_major": 0}


def select_cuda_plan(gpu_info: dict[str, Any] | None = None, *, mirror: str = "tuna") -> dict[str, Any]:
    """Choose the best PyTorch CUDA wheel plan for the detected NVIDIA driver & GPU architecture."""
    info = gpu_info if gpu_info is not None else probe_nvidia_gpu_details()
    gpu_name = str(info.get("gpu_name") or "")
    driver = str(info.get("driver_version") or "")
    driver_major = int(info.get("driver_major") or _parse_driver_major(driver))
    compute_cap = str(info.get("compute_cap") or "")
    blackwell = is_blackwell_gpu(gpu_name, compute_cap)

    if blackwell and driver_major and driver_major < 570:
        raise RuntimeError(
            f"检测到 RTX 50 系列（Blackwell 架构：{gpu_name}），当前驱动版本 {driver} 过低。"
            "请先将 NVIDIA 显卡驱动升级至 570+（推荐 580+）后再安装 CUDA 加速组件。"
        )

    if driver_major == 0 and not gpu_name:
        return {
            "tag": "cu132",
            "variant": _CU132_VARIANT,
            "direct_wheel": _CU132_WHEEL,
            "indexes": ["https://download-r2.pytorch.org/whl/cu132", *CUDA_INDEXES["cu128"]],
            "blackwell": False,
            "gpu_name": "",
            "driver_version": "",
        }

    if driver_major >= 580:
        return {
            "tag": "cu132",
            "variant": _CU132_VARIANT,
            "direct_wheel": _CU132_WHEEL,
            "indexes": ["https://download-r2.pytorch.org/whl/cu132", *CUDA_INDEXES["cu128"]],
            "blackwell": blackwell,
            "gpu_name": gpu_name,
            "driver_version": driver,
        }

    if blackwell or driver_major >= 570:
        urls = list(CUDA_INDEXES["cu128"])
        if mirror == "official":
            urls = [urls[-1]]
        return {
            "tag": "cu128",
            "variant": "torch-cu128-cp312",
            "direct_wheel": "",
            "indexes": urls,
            "blackwell": blackwell,
            "gpu_name": gpu_name,
            "driver_version": driver,
        }

    urls = list(CUDA_INDEXES["cu124"])
    if mirror == "official":
        urls = [urls[-1]]
    return {
        "tag": "cu124",
        "variant": "torch-cu124-cp312",
        "direct_wheel": "",
        "indexes": urls,
        "blackwell": False,
        "gpu_name": gpu_name,
        "driver_version": driver,
    }


def _run_cuda_smoke(target: Path | None = None, python_exe: str | None = None) -> tuple[bool, str]:
    py = python_exe or sys.executable
    target_str = str(target) if target is not None else ""
    try:
        proc = subprocess.run(
            [py, "-I", "-c", _SMOKE_CODE, target_str] if target_str else [py, "-c", _SMOKE_CODE],
            timeout=60,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0:
            out = (proc.stdout or "").strip().splitlines()
            return True, (out[-1] if out else "OK")
        err = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["CUDA smoke test failed"])[-1]
        return False, err
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)


def _usable(target: Path) -> bool:
    if not (target / "torch" / "__init__.py").is_file():
        return False
    ok, _ = _run_cuda_smoke(target)
    return ok


def preflight_check_cuda(python_exe: str | None = None) -> tuple[bool, str]:
    """Run a real GPU matmul check before switching to forced CUDA inference/training."""
    ok, msg = _run_cuda_smoke(None, python_exe=python_exe)
    if ok:
        return True, msg
    lower = msg.lower()
    if "cpu_only_torch" in lower or "not compiled with cuda" in lower:
        return (
            False,
            "当前安装的是 CPU 版 PyTorch，无法强制启用 NVIDIA CUDA。请前往「模型训练」页点击「一键安装 CUDA 加速」后再切换。",
        )
    if "no kernel image" in lower or "sm_120" in lower or "blackwell" in lower:
        return (
            False,
            "当前 PyTorch CUDA 版本不支持本机显卡架构（RTX 50 系列需 CUDA 12.8/13.2 与 570+ 驱动）。请升级驱动后重新安装 CUDA 加速组件。",
        )
    if "cuda_not_available" in lower:
        return (
            False,
            "PyTorch 无法初始化 CUDA 设备（torch.cuda.is_available() 为 False）。请检查 NVIDIA 驱动版本，或先切回「自动选择」/「CPU」。",
        )
    return False, f"CUDA 预检未通过：{msg[:220]}（请升级驱动或切回自动/CPU 模式）"


def activate(root: Path) -> bool:
    """Called before any torch imports. Preserves any verified working CUDA overlay across upgrades."""
    base = root / "data" / "cuda"
    if not base.is_dir():
        return False
    candidates: list[Path] = []
    try:
        plan = select_cuda_plan()
        preferred = base / plan["variant"]
        if preferred.is_dir():
            candidates.append(preferred)
    except Exception:
        pass
    for entry in sorted(base.iterdir(), reverse=True):
        if entry.is_dir() and entry not in candidates and (entry / "torch" / "__init__.py").is_file():
            candidates.append(entry)
    for target in candidates:
        if _usable(target):
            sys.path.insert(0, str(target))
            os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, (str(target), os.getenv("PYTHONPATH"))))
            return True
    return False


def install(root: Path, run, emit, *, mirror: str = "tuna") -> bool:
    gpu_info = probe_nvidia_gpu_details()
    plan = select_cuda_plan(gpu_info, mirror=mirror)
    base = root / "data" / "cuda"
    base.mkdir(parents=True, exist_ok=True)
    target = base / plan["variant"]
    if target.exists():
        if _usable(target):
            gpu_label = gpu_info.get("gpu_name") or plan["tag"].upper()
            emit(f"[CUDA] 已检测到可用 {plan['tag'].upper()} 加速组件（{gpu_label}），无需重复安装。")
            return True
        shutil.rmtree(target, ignore_errors=True)

    driver_note = f"，驱动 {gpu_info['driver_version']}" if gpu_info.get("driver_version") else ""
    gpu_label = gpu_info.get("gpu_name") or "NVIDIA GPU"
    emit(
        f"[CUDA] 检测到 {gpu_label}{driver_note}，自动匹配 {plan['tag'].upper()} 版 PyTorch（内置 CPU 环境保持不变）。"
    )
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        staged = Path(tmp) / "wheel"
        rc = 1
        if plan["direct_wheel"]:
            emit(f"[CUDA] 正在下载校验版 {plan['variant']} wheel…")
            rc = run(
                [
                    sys.executable,
                    "-I",
                    "-m",
                    "pip",
                    "--isolated",
                    "--disable-pip-version-check",
                    "install",
                    "--no-cache-dir",
                    "--no-deps",
                    "--no-index",
                    "--no-compile",
                    "--target",
                    str(staged),
                    plan["direct_wheel"],
                ],
                cwd=root,
                env=dict(os.environ),
                emit=emit,
            )
        if rc != 0:
            for idx_url in plan["indexes"]:
                if staged.exists():
                    shutil.rmtree(staged, ignore_errors=True)
                emit(f"[CUDA] 正在从 {idx_url} 拉取 {plan['tag'].upper()} 版 PyTorch…")
                rc = run(
                    [
                        sys.executable,
                        "-I",
                        "-m",
                        "pip",
                        "--isolated",
                        "--disable-pip-version-check",
                        "install",
                        "--no-cache-dir",
                        "--no-deps",
                        "--no-compile",
                        "--index-url",
                        idx_url,
                        "--target",
                        str(staged),
                        "torch>=2.3",
                    ],
                    cwd=root,
                    env=dict(os.environ),
                    emit=emit,
                )
                if rc == 0:
                    break
                emit(f"[CUDA] 当前源安装失败（退出码 {rc}），准备切换下一源…")

        if rc or not _usable(staged):
            raise RuntimeError(
                f"CUDA ({plan['tag'].upper()}) 下载或真实 GPU 推理校验失败（退出码 {rc}）。请检查网络和 NVIDIA 驱动，内置 CPU 环境仍可正常使用。"
            )
        staged.rename(target)
    emit(f"[CUDA] 真实 GPU 矩阵推理验证通过（{plan['tag'].upper()}），重启应用后生效（后续升级将自动保留该 CUDA 环境）。")
    return True
