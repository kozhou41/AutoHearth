"""Optional Windows acceleration for the packaged interpreter. Never modify the CPU install."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

TORCH = "2.15.0"
_VARIANT = f"torch-{TORCH}-cu132-cp312"
_WHEEL = (
    f"https://download-r2.pytorch.org/whl/cu132/torch-{TORCH}%2Bcu132-cp312-cp312-win_amd64.whl"
    "#sha256=14424b1514fc10a8a2352710234869c9af86a9223b582c3767b7512ec038f979"
)


def _usable(target: Path) -> bool:
    if not (target / "torch" / "__init__.py").is_file():
        return False
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c",
             "import sys; sys.path.insert(0, sys.argv[1]); import torch; "
             "assert torch.version.cuda and torch.cuda.is_available(); "
             "assert torch.ones(1, device='cuda').item() == 1", str(target)],
            timeout=60, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def activate(root: Path) -> bool:
    """Called before any torch imports. A bad DLL or incompatible driver leaves CPU working."""
    target = root / "data" / "cuda" / _VARIANT
    if not target.is_dir() or not _usable(target):
        return False
    sys.path.insert(0, str(target))
    os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, (str(target), os.getenv("PYTHONPATH"))))
    return True


def install(root: Path, run, emit) -> bool:
    base = root / "data" / "cuda"
    base.mkdir(parents=True, exist_ok=True)
    target = base / _VARIANT
    if target.exists():
        if _usable(target):
            return True
        raise RuntimeError("CUDA 组件不可用，请检查 NVIDIA 驱动。仍可使用 CPU。")
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        staged = Path(tmp) / "wheel"
        emit("正在下载可选 CUDA 组件，内置 CPU 环境将保持不变。")
        rc = run(
            [sys.executable, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check",
             "install", "--no-cache-dir", "--no-deps", "--no-index", "--no-compile",
             "--target", str(staged), _WHEEL],
            cwd=root, env=dict(os.environ), emit=emit,
        )
        if rc or not _usable(staged):
            raise RuntimeError("CUDA 组件下载或显卡验证失败，请检查网络和 NVIDIA 驱动。仍可使用 CPU。")
        staged.rename(target)
    emit("CUDA 验证通过，重启应用后生效。")
    return True
