from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    seed_url: HttpUrl
    anime_title: str | None = Field(default=None, max_length=200)
    source_scope: str = "playlist_or_channel"


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    seed_url: str
    anime_title: str | None
    source_scope: str
    status: str
    created_at: datetime
    updated_at: datetime


class EpisodeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    youtube_id: str
    title: str
    source_url: str
    sort_index: int
    download_status: str
    process_status: str
    raw_audio_path: str | None
    denoised_audio_path: str | None
    metadata_json: dict


class ReferenceAudioRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    file_path: str
    duration_seconds: float
    created_at: datetime


class CharacterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    threshold_accept: float = 0.78
    threshold_review: float = 0.65


class CharacterUpdate(BaseModel):
    name: str | None = None
    threshold_accept: float | None = None
    threshold_review: float | None = None


class CharacterRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    name: str
    threshold_accept: float
    threshold_review: float
    embedding_json: list[float] | None
    references: list[ReferenceAudioRead] = []
    created_at: datetime
    updated_at: datetime


class SegmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    episode_id: int
    predicted_character_id: int | None
    assigned_character_id: int | None
    file_path: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    match_score: float
    quality_score: float
    quality_grade: str
    review_state: str
    notes: str | None
    is_active: bool
    updated_at: datetime


class SegmentUpdate(BaseModel):
    assigned_character_id: int | None = None
    quality_grade: str | None = None
    review_state: str | None = None
    notes: str | None = None


class SegmentTrimRequest(BaseModel):
    start_offset: float = Field(ge=0)
    end_offset: float = Field(gt=0)


class SegmentSplitRequest(BaseModel):
    split_offset: float = Field(gt=0)


class SegmentMergeRequest(BaseModel):
    segment_ids: list[int] = Field(min_length=2)


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int | None
    job_type: str
    status: str
    stage: str
    progress: float
    detail: str | None
    error_message: str | None
    payload_json: dict
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ExportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    export_dir: str
    manifest_path: str
    csv_path: str
    created_at: datetime


class EnvironmentRead(BaseModel):
    python_version: str
    ffmpeg_available: bool
    yt_dlp_available: bool
    demucs_available: bool
    gpu_hint: bool
