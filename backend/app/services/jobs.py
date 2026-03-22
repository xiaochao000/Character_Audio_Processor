from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.events import EventManager
from app.models import CharacterProfile, Episode, Job, JobStatus, Project, ProjectStatus
from app.services import audio as audio_service
from app.services.discovery import discover_episodes
from app.services.filesystem import ensure_project_dirs


_runner_instance: "JobRunner | None" = None


def set_job_runner(runner: "JobRunner") -> None:
    global _runner_instance
    _runner_instance = runner


def get_job_runner() -> "JobRunner | None":
    return _runner_instance


class JobRunner:
    def __init__(self, event_manager: EventManager) -> None:
        self._event_manager = event_manager
        self._session_factory: Callable[[], Session] | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._download_lock = threading.Lock()
        self._download_interrupts: dict[int, threading.Event] = {}
        self._download_current_episode: dict[int, int] = {}
        self._active_download_projects: set[int] = set()
        self._current_download_project_id: int | None = None
        self._preferred_download_project_id: int | None = None

    def configure(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        if self._session_factory is None:
            raise RuntimeError("JobRunner session factory is not configured.")
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="job-runner", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)

    def has_active_download(self, project_id: int) -> bool:
        with self._download_lock:
            return project_id in self._active_download_projects

    def request_download_priority(self, project_id: int, episode_id: int | None = None) -> None:
        with self._download_lock:
            self._preferred_download_project_id = project_id
            current_project_id = self._current_download_project_id
            if current_project_id is None:
                return

            if current_project_id != project_id:
                interrupt = self._download_interrupts.get(current_project_id)
                if interrupt:
                    interrupt.set()
                return

            current_episode_id = self._download_current_episode.get(project_id)
            interrupt = self._download_interrupts.get(project_id)
            if interrupt and episode_id is not None and current_episode_id and current_episode_id != episode_id:
                interrupt.set()

    def request_episode_priority(self, project_id: int, episode_id: int) -> None:
        self.request_download_priority(project_id, episode_id)

    def interrupt_download(self, project_id: int) -> None:
        with self._download_lock:
            interrupt = self._download_interrupts.get(project_id)
            if interrupt:
                interrupt.set()

    def _begin_episode_download(self, project_id: int, episode_id: int) -> threading.Event:
        with self._download_lock:
            interrupt = self._download_interrupts.setdefault(project_id, threading.Event())
            interrupt.clear()
            self._active_download_projects.add(project_id)
            self._current_download_project_id = project_id
            self._download_current_episode[project_id] = episode_id
            return interrupt

    def _finish_episode_download(self, project_id: int) -> None:
        with self._download_lock:
            current = self._download_interrupts.get(project_id)
            if current:
                current.clear()
            self._download_current_episode.pop(project_id, None)

    def _finish_project_download(self, project_id: int) -> None:
        with self._download_lock:
            self._active_download_projects.discard(project_id)
            current = self._download_interrupts.get(project_id)
            if current:
                current.clear()
            self._download_current_episode.pop(project_id, None)
            if self._current_download_project_id == project_id:
                self._current_download_project_id = None

    def _clear_download_priority(self, project_id: int) -> None:
        with self._download_lock:
            if self._preferred_download_project_id == project_id:
                self._preferred_download_project_id = None

    def _should_yield_to_other_project(self, project_id: int) -> bool:
        with self._download_lock:
            return self._preferred_download_project_id is not None and self._preferred_download_project_id != project_id

    def _broadcast(self, payload: dict[str, Any]) -> None:
        self._event_manager.broadcast_from_thread(payload)

    def _update_job(self, db: Session, job: Job, stage: str, progress: float, detail: str | None = None) -> None:
        job.stage = stage
        job.progress = progress
        if detail is not None:
            job.detail = detail
        db.add(job)
        db.commit()
        db.refresh(job)
        self._broadcast(
            {
                "type": "job.updated",
                "job_id": job.id,
                "project_id": job.project_id,
                "stage": stage,
                "progress": progress,
                "detail": detail,
            }
        )

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            session_factory = self._session_factory
            if session_factory is None:
                time.sleep(1)
                continue
            with session_factory() as db:
                job = self._select_next_queued_job(db)
                if not job:
                    time.sleep(1)
                    continue
                try:
                    self._execute_job(db, job)
                except Exception as exc:
                    job.status = JobStatus.FAILED.value
                    job.error_message = str(exc)
                    job.finished_at = datetime.utcnow()
                    if job.project_id:
                        project = db.get(Project, job.project_id)
                        if project:
                            project.status = ProjectStatus.ERROR.value
                            db.add(project)
                    db.add(job)
                    db.commit()
                    self._broadcast({"type": "job.failed", "job_id": job.id, "project_id": job.project_id, "error": str(exc)})

    def _select_next_queued_job(self, db: Session) -> Job | None:
        queued_jobs = db.scalars(select(Job).where(Job.status == JobStatus.QUEUED.value).order_by(Job.created_at)).all()
        if not queued_jobs:
            return None

        def is_paused_download(job: Job) -> bool:
            if job.job_type != "download_project_audio" or job.project_id is None:
                return False
            project = db.get(Project, job.project_id)
            return bool(project and project.status == ProjectStatus.PAUSED.value)

        with self._download_lock:
            preferred_project_id = self._preferred_download_project_id

        if preferred_project_id is not None:
            for job in queued_jobs:
                if (
                    job.job_type == "download_project_audio"
                    and job.project_id == preferred_project_id
                    and not is_paused_download(job)
                ):
                    return job

        for job in queued_jobs:
            if is_paused_download(job):
                continue
            return job
        return None

    def _execute_job(self, db: Session, job: Job) -> None:
        job.status = JobStatus.RUNNING.value
        job.started_at = datetime.utcnow()
        db.add(job)
        db.commit()
        db.refresh(job)

        project = db.get(Project, job.project_id) if job.project_id else None

        def progress(stage: str, progress_value: float, detail: str | None = None) -> None:
            self._update_job(db, job, stage, progress_value, detail)

        requeue_current_job = False

        if job.job_type == "discover_project":
            if not project:
                raise RuntimeError("Project not found.")
            project.status = ProjectStatus.DISCOVERING.value
            db.add(project)
            db.commit()
            progress("discover", 0.1, "Discovering episode candidates")
            episodes = discover_episodes(db, project)
            project.status = ProjectStatus.READY.value
            db.add(project)
            db.commit()
            progress("discover", 1.0, f"Discovered {len(episodes)} episodes")

        elif job.job_type == "download_project_audio":
            if not project:
                raise RuntimeError("Project not found.")
            requeue_current_job = self._run_project_download_queue(db, job, project, progress)

        elif job.job_type == "run_project_pipeline":
            if not project:
                raise RuntimeError("Project not found.")
            project.status = ProjectStatus.PROCESSING.value
            db.add(project)
            db.commit()
            episodes = db.scalars(select(Episode).where(Episode.project_id == project.id).order_by(Episode.sort_index)).all()
            if not episodes:
                episodes = discover_episodes(db, project)
                db.commit()

            total = max(len(episodes), 1)
            for index, episode in enumerate(episodes, start=1):
                progress("process", (index - 1) / total, f"Processing episode {episode.sort_index}")
                result = audio_service.process_episode(db, project, episode)
                db.add(episode)
                db.commit()
                progress("segment", index / total, f"Episode {episode.sort_index}: {result.segment_count} segments")

            progress("embed", 0.9, "Rebuilding character embeddings")
            characters = db.scalars(select(CharacterProfile).where(CharacterProfile.project_id == project.id)).all()
            for character in characters:
                audio_service.rebuild_character_embedding(db, character)
                db.add(character)
            db.commit()

            progress("identify", 0.96, "Identifying characters and scoring clips")
            audio_service.identify_project_segments(db, project)
            project.status = ProjectStatus.REVIEW.value
            db.add(project)
            db.commit()
            progress("score", 1.0, "Processing complete; ready for review")

        elif job.job_type == "rebuild_character_embeddings":
            character = db.get(CharacterProfile, int(job.payload_json["character_id"]))
            if not character:
                raise RuntimeError("Character not found.")
            audio_service.rebuild_character_embedding(db, character)
            db.add(character)
            db.commit()
            progress("embed", 1.0, f"Updated embedding for {character.name}")

        elif job.job_type == "export_project":
            if not project:
                raise RuntimeError("Project not found.")
            bundle = audio_service.create_export_bundle(db, project)
            db.add(bundle)
            project.status = ProjectStatus.COMPLETED.value
            db.add(project)
            db.commit()
            progress("export", 1.0, "Export complete")

        else:
            raise RuntimeError(f"Unknown job type: {job.job_type}")

        if requeue_current_job:
            job.status = JobStatus.QUEUED.value
            job.stage = "queued"
            job.started_at = None
            db.add(job)
            db.commit()
            return

        job.status = JobStatus.SUCCEEDED.value
        job.finished_at = datetime.utcnow()
        db.add(job)
        db.commit()
        self._broadcast({"type": "job.succeeded", "job_id": job.id, "project_id": job.project_id, "stage": job.stage})

    def _select_next_download_episode(self, project: Project, episodes: list[Episode]) -> Episode | None:
        config = dict(project.config_json or {})
        priority_episode_id = config.get("priority_episode_id")
        pending_episodes = [episode for episode in episodes if episode.download_status == "pending"]
        if priority_episode_id is not None:
            for episode in pending_episodes:
                if episode.id == priority_episode_id:
                    return episode

        cursor_sort_index = config.get("download_cursor_sort_index")
        if isinstance(cursor_sort_index, str) and cursor_sort_index.isdigit():
            cursor_sort_index = int(cursor_sort_index)
        if isinstance(cursor_sort_index, (int, float)):
            for episode in pending_episodes:
                if episode.sort_index > int(cursor_sort_index):
                    return episode

        return pending_episodes[0] if pending_episodes else None

    def _run_project_download_queue(
        self,
        db: Session,
        job: Job,
        project: Project,
        progress: Callable[[str, float, str | None], None],
    ) -> bool:
        project_id = project.id
        try:
            project.status = ProjectStatus.DOWNLOADING.value
            db.add(project)
            db.commit()

            episodes = db.scalars(select(Episode).where(Episode.project_id == project.id).order_by(Episode.sort_index)).all()
            if not episodes:
                episodes = discover_episodes(db, project)
                db.commit()

            total = max(len(episodes), 1)
            downloaded_count = sum(1 for episode in episodes if episode.download_status == "done")
            progress("download", downloaded_count / total, "Waiting for episode selection")

            raw_dir = ensure_project_dirs(project.id)["raw"]

            while True:
                # Refresh ORM state so priority changes from API requests are visible to the worker session.
                db.expire_all()
                project = db.get(Project, project.id)
                if not project:
                    break
                if project.status == ProjectStatus.PAUSED.value:
                    progress("download", downloaded_count / total, f"Download paused for project {project_id}")
                    return True
                episodes = db.scalars(select(Episode).where(Episode.project_id == project.id).order_by(Episode.sort_index)).all()
                next_episode = self._select_next_download_episode(project, episodes)
                if next_episode is None:
                    break

                interrupt_event = self._begin_episode_download(project.id, next_episode.id)
                next_episode.download_status = "downloading"
                db.add(next_episode)
                db.commit()
                self._broadcast(
                    {
                        "type": "episode.download.started",
                        "project_id": project.id,
                        "episode_id": next_episode.id,
                        "title": next_episode.title,
                    }
                )

                try:
                    raw_path = audio_service.download_episode_audio(next_episode, raw_dir, interrupt_event=interrupt_event)
                except InterruptedError:
                    next_episode = db.get(Episode, next_episode.id)
                    if next_episode:
                        next_episode.download_status = "pending"
                        db.add(next_episode)
                        db.commit()
                    self._broadcast(
                        {
                            "type": "episode.download.interrupted",
                            "project_id": project.id,
                            "episode_id": next_episode.id if next_episode else None,
                            "title": next_episode.title if next_episode else "",
                        }
                    )
                    self._finish_episode_download(project.id)
                    project = db.get(Project, project_id)
                    if project and project.status == ProjectStatus.PAUSED.value:
                        progress("download", downloaded_count / total, f"Paused after episode {next_episode.sort_index}")
                        return True
                    if self._should_yield_to_other_project(project.id):
                        project = db.get(Project, project_id)
                        if project:
                            project.status = ProjectStatus.READY.value
                            db.add(project)
                            db.commit()
                        progress("download", downloaded_count / total, f"Paused project {project_id} for another prioritized download")
                        return True
                    continue
                except Exception as exc:
                    next_episode = db.get(Episode, next_episode.id)
                    if next_episode:
                        next_episode.download_status = "failed"
                        db.add(next_episode)
                        db.commit()
                    self._broadcast(
                        {
                            "type": "episode.download.failed",
                            "project_id": project.id,
                            "episode_id": next_episode.id if next_episode else None,
                            "title": next_episode.title if next_episode else "",
                            "error": str(exc),
                        }
                    )
                    self._finish_episode_download(project.id)
                    continue

                self._finish_episode_download(project.id)
                next_episode = db.get(Episode, next_episode.id)
                if next_episode:
                    next_episode.raw_audio_path = str(raw_path.resolve())
                    next_episode.download_status = "done"
                    db.add(next_episode)

                project = db.get(Project, project.id)
                config = dict(project.config_json or {})
                config["download_cursor_sort_index"] = next_episode.sort_index
                config["download_cursor_episode_id"] = next_episode.id
                if config.get("priority_episode_id") == next_episode.id:
                    config.pop("priority_episode_id", None)
                    project.config_json = config
                    db.add(project)
                else:
                    project.config_json = config
                    db.add(project)

                db.commit()
                refreshed_episodes = db.scalars(
                    select(Episode).where(Episode.project_id == project.id).order_by(Episode.sort_index)
                ).all()
                downloaded_count = sum(1 for episode in refreshed_episodes if episode.download_status == "done")
                progress("download", min(downloaded_count / total, 1.0), f"Downloaded episode {next_episode.sort_index}")
                self._broadcast(
                    {
                        "type": "episode.download.completed",
                        "project_id": project.id,
                        "episode_id": next_episode.id,
                        "title": next_episode.title,
                    }
                )

            project = db.get(Project, project.id)
            if project:
                project.status = ProjectStatus.READY.value
                db.add(project)
                db.commit()
            self._clear_download_priority(project.id)
            progress("download", 1.0, "Download queue complete")
            return False
        finally:
            self._finish_project_download(project_id)


def recover_incomplete_work(session_factory: Callable[[], Session]) -> None:
    with session_factory() as db:
        changed = False

        downloading_episodes = db.scalars(select(Episode).where(Episode.download_status == "downloading")).all()
        for episode in downloading_episodes:
            episode.download_status = "pending"
            db.add(episode)
            changed = True

        running_jobs = db.scalars(select(Job).where(Job.status == JobStatus.RUNNING.value)).all()
        for job in running_jobs:
            job.status = JobStatus.QUEUED.value
            job.stage = "queued"
            job.started_at = None
            job.finished_at = None
            job.error_message = None
            db.add(job)
            changed = True

        transient_projects = db.scalars(
            select(Project).where(
                Project.status.in_(
                    [
                        ProjectStatus.DISCOVERING.value,
                        ProjectStatus.DOWNLOADING.value,
                        ProjectStatus.PROCESSING.value,
                    ]
                )
            )
        ).all()
        for project in transient_projects:
            project.status = ProjectStatus.READY.value
            db.add(project)
            changed = True

        if changed:
            db.commit()


def enqueue_job(db: Session, job_type: str, project_id: int | None = None, payload: dict[str, Any] | None = None) -> Job:
    job = Job(project_id=project_id, job_type=job_type, payload_json=payload or {})
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def enqueue_project_download(db: Session, project_id: int, episode_id: int | None = None) -> Job:
    project = db.get(Project, project_id)
    if not project:
        raise RuntimeError("Project not found.")

    if project.status == ProjectStatus.PAUSED.value:
        project.status = ProjectStatus.READY.value

    if episode_id is not None:
        episode = db.get(Episode, episode_id)
        if episode and episode.project_id == project_id and episode.download_status != "done":
            episode.download_status = "pending"
            db.add(episode)
    else:
        failed_episodes = db.scalars(select(Episode).where(Episode.project_id == project_id, Episode.download_status == "failed")).all()
        for episode in failed_episodes:
            episode.download_status = "pending"
            db.add(episode)

    config = dict(project.config_json or {})
    if episode_id is not None:
        config["priority_episode_id"] = episode_id
    project.config_json = config
    db.add(project)
    db.commit()

    runner = get_job_runner()
    if runner is not None:
        runner.request_download_priority(project_id, episode_id)

    existing = db.scalars(
        select(Job)
        .where(
            Job.project_id == project_id,
            Job.job_type == "download_project_audio",
            Job.status.in_([JobStatus.QUEUED.value, JobStatus.RUNNING.value]),
        )
        .order_by(Job.created_at.desc())
    ).first()
    if existing:
        if existing.status == JobStatus.RUNNING.value and (runner is None or not runner.has_active_download(project_id)):
            existing.status = JobStatus.QUEUED.value
            existing.stage = "queued"
            existing.started_at = None
            existing.finished_at = None
            existing.error_message = None
            db.add(existing)
            db.commit()
            db.refresh(existing)
        return existing

    return enqueue_job(db, "download_project_audio", project_id=project_id)


def pause_project_download(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise RuntimeError("Project not found.")

    project.status = ProjectStatus.PAUSED.value
    db.add(project)
    db.commit()
    db.refresh(project)

    runner = get_job_runner()
    if runner is not None:
        runner.interrupt_download(project_id)
    return project
