from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.environment import get_environment_report, require_ffmpeg
from app.db import get_db
from app.models import CharacterProfile, Episode, ExportBundle, Job, Project, ReferenceAudio, Segment
from app.schemas import (
    CharacterCreate,
    CharacterRead,
    CharacterUpdate,
    EnvironmentRead,
    EpisodeRead,
    ExportRead,
    JobRead,
    ProjectCreate,
    ProjectRead,
    SegmentMergeRequest,
    SegmentRead,
    SegmentSplitRequest,
    SegmentTrimRequest,
    SegmentUpdate,
)
from app.services import audio as audio_service
from app.services.filesystem import ensure_project_dirs, save_upload, slugify, validate_audio_extension
from app.services.jobs import enqueue_job, enqueue_project_download, pause_project_download


router = APIRouter(prefix="/api")


def _get_project_or_404(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


def _get_character_or_404(db: Session, character_id: int) -> CharacterProfile:
    character = db.get(CharacterProfile, character_id)
    if not character:
        raise HTTPException(status_code=404, detail="Character not found.")
    return character


def _get_segment_or_404(db: Session, segment_id: int) -> Segment:
    segment = db.get(Segment, segment_id)
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found.")
    return segment


def _get_episode_or_404(db: Session, project_id: int, episode_id: int) -> Episode:
    episode = db.get(Episode, episode_id)
    if not episode or episode.project_id != project_id:
        raise HTTPException(status_code=404, detail="Episode not found.")
    return episode


@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/environment", response_model=EnvironmentRead)
def environment_info() -> EnvironmentRead:
    return EnvironmentRead(**asdict(get_environment_report()))


@router.get("/projects", response_model=list[ProjectRead])
def list_projects(db: Session = Depends(get_db)) -> list[Project]:
    return db.scalars(select(Project).order_by(Project.created_at.desc())).all()


@router.post("/projects", response_model=ProjectRead)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> Project:
    project = Project(
        name=payload.name,
        seed_url=str(payload.seed_url),
        anime_title=payload.anime_title,
        source_scope=payload.source_scope,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    ensure_project_dirs(project.id)
    return project


@router.get("/projects/{project_id}", response_model=ProjectRead)
def get_project(project_id: int, db: Session = Depends(get_db)) -> Project:
    return _get_project_or_404(db, project_id)


@router.get("/projects/{project_id}/episodes", response_model=list[EpisodeRead])
def list_episodes(project_id: int, db: Session = Depends(get_db)) -> list[Episode]:
    _get_project_or_404(db, project_id)
    return db.scalars(select(Episode).where(Episode.project_id == project_id).order_by(Episode.sort_index)).all()


@router.post("/projects/{project_id}/discover", response_model=JobRead)
def queue_discovery(project_id: int, db: Session = Depends(get_db)) -> Job:
    _get_project_or_404(db, project_id)
    return enqueue_job(db, "discover_project", project_id=project_id)


@router.post("/projects/{project_id}/downloads/start", response_model=JobRead)
def start_project_downloads(project_id: int, db: Session = Depends(get_db)) -> Job:
    _get_project_or_404(db, project_id)
    try:
        require_ffmpeg()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return enqueue_project_download(db, project_id)


@router.post("/projects/{project_id}/downloads/pause", response_model=ProjectRead)
def pause_downloads(project_id: int, db: Session = Depends(get_db)) -> Project:
    _get_project_or_404(db, project_id)
    return pause_project_download(db, project_id)


@router.post("/projects/{project_id}/downloads/resume", response_model=JobRead)
def resume_downloads(project_id: int, db: Session = Depends(get_db)) -> Job:
    _get_project_or_404(db, project_id)
    try:
        require_ffmpeg()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return enqueue_project_download(db, project_id)


@router.post("/projects/{project_id}/episodes/{episode_id}/download", response_model=JobRead)
def prioritize_episode_download(project_id: int, episode_id: int, db: Session = Depends(get_db)) -> Job:
    _get_project_or_404(db, project_id)
    _get_episode_or_404(db, project_id, episode_id)
    try:
        require_ffmpeg()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return enqueue_project_download(db, project_id, episode_id=episode_id)


@router.post("/projects/{project_id}/episodes/upload", response_model=EpisodeRead)
def upload_episode_audio(
    project_id: int,
    title: str | None = Form(default=None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> Episode:
    project = _get_project_or_404(db, project_id)
    validate_audio_extension(file.filename or "")
    try:
        require_ffmpeg()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    dirs = ensure_project_dirs(project.id)
    next_sort_index = (
        db.scalars(select(Episode.sort_index).where(Episode.project_id == project.id).order_by(Episode.sort_index.desc())).first() or 0
    ) + 1
    episode_title = (title or Path(file.filename or "manual-upload").stem).strip() or f"手动导入 {next_sort_index}"
    safe_stem = slugify(episode_title)
    original_suffix = Path(file.filename or "").suffix.lower() or ".wav"
    temp_input = dirs["temp"] / f"manual-{project.id}-{next_sort_index}-{int(datetime.utcnow().timestamp())}{original_suffix}"
    save_upload(file, temp_input)

    raw_path = dirs["raw"] / f"{next_sort_index:03d}-manual-{safe_stem}.wav"
    duplicate_index = 2
    while raw_path.exists():
        raw_path = dirs["raw"] / f"{next_sort_index:03d}-manual-{safe_stem}-{duplicate_index}.wav"
        duplicate_index += 1

    try:
        audio_service.standardize_audio(temp_input, raw_path)
    except Exception as exc:
        temp_input.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    temp_input.unlink(missing_ok=True)

    duration_seconds = audio_service.get_wav_duration(raw_path)
    episode = Episode(
        project_id=project.id,
        youtube_id=f"manual-{project.id:04d}-{next_sort_index:04d}",
        title=episode_title,
        source_url=f"manual-upload://{file.filename or raw_path.name}",
        sort_index=next_sort_index,
        download_status="done",
        process_status="pending",
        raw_audio_path=str(raw_path.resolve()),
        metadata_json={
            "manual_upload": True,
            "original_filename": file.filename or raw_path.name,
            "duration_seconds": duration_seconds,
        },
    )
    db.add(episode)
    db.commit()
    db.refresh(episode)
    return episode


@router.post("/projects/{project_id}/pipeline", response_model=JobRead)
def queue_pipeline(project_id: int, db: Session = Depends(get_db)) -> Job:
    _get_project_or_404(db, project_id)
    try:
        require_ffmpeg()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return enqueue_job(db, "run_project_pipeline", project_id=project_id)


@router.post("/projects/{project_id}/export", response_model=JobRead)
def queue_export(project_id: int, db: Session = Depends(get_db)) -> Job:
    _get_project_or_404(db, project_id)
    return enqueue_job(db, "export_project", project_id=project_id)


@router.get("/projects/{project_id}/jobs", response_model=list[JobRead])
def list_project_jobs(project_id: int, db: Session = Depends(get_db)) -> list[Job]:
    _get_project_or_404(db, project_id)
    return db.scalars(select(Job).where(Job.project_id == project_id).order_by(Job.created_at.desc())).all()


@router.get("/jobs", response_model=list[JobRead])
def list_jobs(db: Session = Depends(get_db)) -> list[Job]:
    return db.scalars(select(Job).order_by(Job.created_at.desc())).all()


@router.get("/projects/{project_id}/exports", response_model=list[ExportRead])
def list_exports(project_id: int, db: Session = Depends(get_db)) -> list[ExportBundle]:
    _get_project_or_404(db, project_id)
    return db.scalars(select(ExportBundle).where(ExportBundle.project_id == project_id).order_by(ExportBundle.created_at.desc())).all()


@router.get("/projects/{project_id}/characters", response_model=list[CharacterRead])
def list_characters(project_id: int, db: Session = Depends(get_db)) -> list[CharacterProfile]:
    _get_project_or_404(db, project_id)
    return db.scalars(
        select(CharacterProfile)
        .where(CharacterProfile.project_id == project_id)
        .options(selectinload(CharacterProfile.references))
        .order_by(CharacterProfile.created_at.desc())
    ).all()


@router.post("/projects/{project_id}/characters", response_model=CharacterRead)
def create_character(project_id: int, payload: CharacterCreate, db: Session = Depends(get_db)) -> CharacterProfile:
    _get_project_or_404(db, project_id)
    character = CharacterProfile(
        project_id=project_id,
        name=payload.name,
        threshold_accept=payload.threshold_accept,
        threshold_review=payload.threshold_review,
    )
    db.add(character)
    db.commit()
    db.refresh(character)
    return character


@router.patch("/characters/{character_id}", response_model=CharacterRead)
def update_character(character_id: int, payload: CharacterUpdate, db: Session = Depends(get_db)) -> CharacterProfile:
    character = _get_character_or_404(db, character_id)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(character, field, value)
    db.add(character)
    db.commit()
    db.refresh(character)
    return character


@router.delete("/characters/{character_id}")
def delete_character(character_id: int, db: Session = Depends(get_db)) -> dict[str, str]:
    character = _get_character_or_404(db, character_id)
    db.delete(character)
    db.commit()
    return {"status": "deleted"}


@router.post("/characters/{character_id}/references", response_model=CharacterRead)
def upload_character_reference(
    character_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> CharacterProfile:
    character = _get_character_or_404(db, character_id)
    validate_audio_extension(file.filename or "")
    dirs = ensure_project_dirs(character.project_id)
    character_dir = dirs["characters"] / f"character-{character.id:04d}"
    original_name = slugify(Path(file.filename or "reference").stem)
    temp_input = character_dir / f"{original_name}-upload{Path(file.filename or '').suffix.lower()}"
    save_upload(file, temp_input)

    standardized_path = character_dir / f"{original_name}.wav"
    try:
        audio_service.standardize_audio(temp_input, standardized_path)
    except Exception as exc:
        temp_input.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    temp_input.unlink(missing_ok=True)

    duration_seconds = audio_service.get_wav_duration(standardized_path)
    reference = ReferenceAudio(
        character_id=character.id,
        original_filename=file.filename or standardized_path.name,
        file_path=str(standardized_path.resolve()),
        duration_seconds=duration_seconds,
        embedding_json=audio_service.compute_embedding(standardized_path),
    )
    db.add(reference)
    db.flush()
    db.refresh(character)
    audio_service.rebuild_character_embedding(db, character)
    db.add(character)
    db.commit()
    return db.scalars(
        select(CharacterProfile).where(CharacterProfile.id == character.id).options(selectinload(CharacterProfile.references))
    ).one()


@router.post("/characters/{character_id}/rebuild", response_model=JobRead)
def queue_rebuild_embeddings(character_id: int, db: Session = Depends(get_db)) -> Job:
    character = _get_character_or_404(db, character_id)
    return enqueue_job(db, "rebuild_character_embeddings", project_id=character.project_id, payload={"character_id": character.id})


@router.get("/projects/{project_id}/segments", response_model=list[SegmentRead])
def list_segments(
    project_id: int,
    review_state: str | None = Query(default=None),
    character_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[Segment]:
    _get_project_or_404(db, project_id)
    query = select(Segment).where(Segment.project_id == project_id, Segment.is_active.is_(True)).order_by(Segment.updated_at.desc())
    if review_state:
        query = query.where(Segment.review_state == review_state)
    if character_id:
        query = query.where(Segment.assigned_character_id == character_id)
    return db.scalars(query).all()


@router.patch("/segments/{segment_id}", response_model=SegmentRead)
def update_segment(segment_id: int, payload: SegmentUpdate, db: Session = Depends(get_db)) -> Segment:
    segment = _get_segment_or_404(db, segment_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(segment, field, value)
    db.add(segment)
    db.commit()
    db.refresh(segment)
    return segment


@router.post("/segments/{segment_id}/trim", response_model=SegmentRead)
def trim_segment(segment_id: int, payload: SegmentTrimRequest, db: Session = Depends(get_db)) -> Segment:
    segment = _get_segment_or_404(db, segment_id)
    try:
        updated = audio_service.trim_segment_audio(segment, payload.start_offset, payload.end_offset)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.add(updated)
    db.commit()
    db.refresh(updated)
    return updated


@router.post("/segments/{segment_id}/split", response_model=SegmentRead)
def split_segment(segment_id: int, payload: SegmentSplitRequest, db: Session = Depends(get_db)) -> Segment:
    segment = _get_segment_or_404(db, segment_id)
    try:
        new_segment = audio_service.split_segment_audio(db, segment, payload.split_offset)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.add(segment)
    db.commit()
    db.refresh(new_segment)
    return new_segment


@router.post("/segments/merge", response_model=SegmentRead)
def merge_segments(payload: SegmentMergeRequest, db: Session = Depends(get_db)) -> Segment:
    segments = db.scalars(
        select(Segment).where(Segment.id.in_(payload.segment_ids), Segment.is_active.is_(True)).order_by(Segment.start_seconds)
    ).all()
    if len(segments) != len(payload.segment_ids):
        raise HTTPException(status_code=404, detail="Some segments were not found.")
    merged = audio_service.merge_segments_audio(db, segments)
    db.add(merged)
    db.commit()
    db.refresh(merged)
    return merged
