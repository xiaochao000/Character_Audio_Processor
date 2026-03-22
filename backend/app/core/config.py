from __future__ import annotations

from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "runtime_data"
PROJECTS_DIR = DATA_DIR / "projects"
DB_PATH = DATA_DIR / "app.db"
MEDIA_URL_PREFIX = "/media"
ALLOWED_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac"}
SEGMENT_SAMPLE_RATE = 16_000
SEGMENT_SAMPLE_WIDTH = 2
SEGMENT_CHANNELS = 1


def ensure_runtime_dirs() -> None:
    for path in (DATA_DIR, PROJECTS_DIR):
        path.mkdir(parents=True, exist_ok=True)
