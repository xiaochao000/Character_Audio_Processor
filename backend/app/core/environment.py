from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass


@dataclass(slots=True)
class EnvironmentReport:
    python_version: str
    ffmpeg_available: bool
    yt_dlp_available: bool
    demucs_available: bool
    gpu_hint: bool


def _command_exists(command: str) -> bool:
    return shutil.which(command) is not None


def _python_module_exists(module_name: str) -> bool:
    try:
        __import__(module_name)
        return True
    except Exception:
        return False


def _gpu_hint() -> bool:
    try:
        output = subprocess.run(
            ["nvidia-smi", "-L"],
            capture_output=True,
            text=True,
            check=False,
        )
        return output.returncode == 0 and bool(output.stdout.strip())
    except Exception:
        return False


def get_environment_report() -> EnvironmentReport:
    return EnvironmentReport(
        python_version=sys.version.split()[0],
        ffmpeg_available=_command_exists("ffmpeg"),
        yt_dlp_available=_python_module_exists("yt_dlp"),
        demucs_available=_command_exists("demucs") or _python_module_exists("demucs"),
        gpu_hint=_gpu_hint(),
    )


def require_ffmpeg() -> None:
    if not _command_exists("ffmpeg"):
        raise RuntimeError("ffmpeg 未安装或不在 PATH 中，无法执行音频标准化、降噪和切片。")
