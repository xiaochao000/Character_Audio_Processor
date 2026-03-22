from __future__ import annotations

import re
import shutil
from pathlib import Path

from fastapi import UploadFile

from app.core.config import ALLOWED_EXTENSIONS, MEDIA_URL_PREFIX, PROJECTS_DIR


SAFE_CHARS_RE = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff._-]+")


def slugify(value: str) -> str:
    cleaned = SAFE_CHARS_RE.sub("-", value.strip())
    cleaned = cleaned.strip("-._")
    return cleaned or "item"


def ensure_project_dirs(project_id: int) -> dict[str, Path]:
    root = PROJECTS_DIR / str(project_id)
    mapping = {
        "root": root,
        "raw": root / "raw",
        "processed": root / "processed",
        "segments": root / "segments",
        "characters": root / "characters",
        "exports": root / "exports",
        "manifests": root / "manifests",
        "temp": root / "temp",
    }
    for path in mapping.values():
        path.mkdir(parents=True, exist_ok=True)
    return mapping


def media_url_for_path(path: str | Path) -> str:
    path_obj = Path(path)
    relative = path_obj.resolve().relative_to(PROJECTS_DIR.parent.resolve())
    return f"{MEDIA_URL_PREFIX}/{relative.as_posix()}"


def save_upload(upload: UploadFile, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as target:
        shutil.copyfileobj(upload.file, target)


def validate_audio_extension(filename: str) -> None:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ValueError(f"不支持的参考音频格式: {suffix or 'unknown'}")
