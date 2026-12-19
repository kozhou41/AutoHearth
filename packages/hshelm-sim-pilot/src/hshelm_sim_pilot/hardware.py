"""Hardware acceleration (CUDA / Apple Silicon MPS / CPU) and .NET 10 probing."""

from __future__ import annotations

import os
import platform
import subprocess
from dataclasses import asdict, dataclass
from typing import Any

from .paths import resolve_dotnet_cli


@dataclass(frozen=True)
class HardwareProbeResult:
    platform: str
    arch: str
    status: str  # cuda_ready | mps_ready | cuda_torch_missing | cuda_driver_missing | cpu_only
    recommended_device: str  # cuda | mps | cpu
    torch_available: bool
    torch_version: str
    cuda_available: bool
    mps_available: bool
    gpu_name: str
    gpu_vram_mb: int
    gpu_driver: str
    bf16_supported: bool
    recommended_inference_procs: int
    dotnet_available: bool
    dotnet_path: str
    dotnet_sdks: tuple[str, ...]
    detail: str

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["dotnet_sdks"] = list(self.dotnet_sdks)
        return out


def _probe_nvidia_smi() -> tuple[str, int, str]:
    try:
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            first = proc.stdout.strip().splitlines()[0]
            parts = [p.strip() for p in first.split(",")]
            name = parts[0] if len(parts) > 0 else ""
            vram = int(float(parts[1])) if len(parts) > 1 and parts[1].replace(".", "", 1).isdigit() else 0
            driver = parts[2] if len(parts) > 2 else ""
            return name, vram, driver
    except Exception:
        pass
    return "", 0, ""


def _probe_windows_nvidia_cim() -> str:
    if os.name != "nt":
        return ""
    try:
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match 'NVIDIA' } | Select-Object -First 1 -ExpandProperty Name)",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6,
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except Exception:
        pass
    return ""


def _probe_dotnet() -> tuple[bool, str, tuple[str, ...]]:
    dotnet = resolve_dotnet_cli()
    if not dotnet:
        return False, "", ()
    try:
        proc = subprocess.run(
            [dotnet, "--list-sdks"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6,
        )
        if proc.returncode == 0:
            sdks = tuple(
                line.split()[0].strip()
                for line in proc.stdout.splitlines()
                if line.strip()
            )
            return True, dotnet, sdks
    except Exception:
        pass
    return True, dotnet, ()


def probe_hardware_acceleration() -> HardwareProbeResult:
    """Detect real GPU/PyTorch/.NET acceleration capabilities on macOS, Windows, and Linux."""
    sys_name = platform.system().lower()
    arch = platform.machine().lower()
    dotnet_ok, dotnet_path, dotnet_sdks = _probe_dotnet()

    torch_ok = False
    torch_ver = ""
    cuda_ok = False
    mps_ok = False
    bf16_ok = False
    gpu_name = ""
    gpu_vram_mb = 0
    gpu_driver = ""

    try:
        import torch  # type: ignore[import-not-found]

        torch_ok = True
        torch_ver = str(getattr(torch, "__version__", ""))
        cuda_ok = bool(torch.cuda.is_available())
        if cuda_ok:
            gpu_name = str(torch.cuda.get_device_name(0))
            props = torch.cuda.get_device_properties(0)
            gpu_vram_mb = int(getattr(props, "total_memory", 0) // (1024 * 1024))
            bf16_ok = bool(getattr(torch.cuda, "is_bf16_supported", lambda: False)())
        mps_backend = getattr(torch.backends, "mps", None)
        mps_ok = bool(mps_backend is not None and mps_backend.is_available())
    except Exception:
        pass

    smi_name, smi_vram, smi_driver = _probe_nvidia_smi()
    if smi_name and not gpu_name:
        gpu_name = smi_name
    if smi_vram and not gpu_vram_mb:
        gpu_vram_mb = smi_vram
    gpu_driver = smi_driver

    if cuda_ok:
        procs = 4 if gpu_vram_mb >= 12000 else (2 if gpu_vram_mb >= 6000 else 1)
        return HardwareProbeResult(
            platform=sys_name,
            arch=arch,
            status="cuda_ready",
            recommended_device="cuda",
            torch_available=torch_ok,
            torch_version=torch_ver,
            cuda_available=True,
            mps_available=mps_ok,
            gpu_name=gpu_name or "NVIDIA CUDA GPU",
            gpu_vram_mb=gpu_vram_mb,
            gpu_driver=gpu_driver,
            bf16_supported=bf16_ok,
            recommended_inference_procs=procs,
            dotnet_available=dotnet_ok,
            dotnet_path=dotnet_path,
            dotnet_sdks=dotnet_sdks,
            detail=f"NVIDIA CUDA 就绪 ({gpu_name or 'CUDA'} / {gpu_vram_mb} MB)",
        )

    if mps_ok:
        return HardwareProbeResult(
            platform=sys_name,
            arch=arch,
            status="mps_ready",
            recommended_device="mps",
            torch_available=torch_ok,
            torch_version=torch_ver,
            cuda_available=False,
            mps_available=True,
            gpu_name="Apple Silicon Metal MPS",
            gpu_vram_mb=0,
            gpu_driver="",
            bf16_supported=False,
            recommended_inference_procs=1,
            dotnet_available=dotnet_ok,
            dotnet_path=dotnet_path,
            dotnet_sdks=dotnet_sdks,
            detail="Apple Silicon Metal MPS 加速就绪",
        )

    if smi_name:
        return HardwareProbeResult(
            platform=sys_name,
            arch=arch,
            status="cuda_torch_missing",
            recommended_device="cpu",
            torch_available=torch_ok,
            torch_version=torch_ver,
            cuda_available=False,
            mps_available=False,
            gpu_name=smi_name,
            gpu_vram_mb=smi_vram,
            gpu_driver=smi_driver,
            bf16_supported=False,
            recommended_inference_procs=1,
            dotnet_available=dotnet_ok,
            dotnet_path=dotnet_path,
            dotnet_sdks=dotnet_sdks,
            detail=f"检测到 {smi_name}，但当前 PyTorch 未启用 CUDA（需安装 CUDA 版 PyTorch）",
        )

    cim_gpu = _probe_windows_nvidia_cim()
    if cim_gpu:
        return HardwareProbeResult(
            platform=sys_name,
            arch=arch,
            status="cuda_driver_missing",
            recommended_device="cpu",
            torch_available=torch_ok,
            torch_version=torch_ver,
            cuda_available=False,
            mps_available=False,
            gpu_name=cim_gpu,
            gpu_vram_mb=0,
            gpu_driver="",
            bf16_supported=False,
            recommended_inference_procs=1,
            dotnet_available=dotnet_ok,
            dotnet_path=dotnet_path,
            dotnet_sdks=dotnet_sdks,
            detail=f"检测到 {cim_gpu}，但 nvidia-smi 不可用（请更新 NVIDIA 驱动）",
        )

    return HardwareProbeResult(
        platform=sys_name,
        arch=arch,
        status="cpu_only",
        recommended_device="cpu",
        torch_available=torch_ok,
        torch_version=torch_ver,
        cuda_available=False,
        mps_available=False,
        gpu_name=platform.processor() or arch,
        gpu_vram_mb=0,
        gpu_driver="",
        bf16_supported=False,
        recommended_inference_procs=1,
        dotnet_available=dotnet_ok,
        dotnet_path=dotnet_path,
        dotnet_sdks=dotnet_sdks,
        detail="未检测到独立 GPU，使用 CPU 模式",
    )
