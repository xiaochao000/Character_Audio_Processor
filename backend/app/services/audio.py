from __future__ import annotations

import csv
import json
import math
import re
import shutil
import subprocess
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import ROOT_DIR, SEGMENT_CHANNELS, SEGMENT_SAMPLE_RATE, SEGMENT_SAMPLE_WIDTH
from app.core.environment import require_ffmpeg
from app.models import CharacterProfile, Episode, ExportBundle, Project, ReviewState, Segment
from app.services.filesystem import ensure_project_dirs, slugify


YOUTUBE_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def _run_ffmpeg(args: list[str]) -> None:
    require_ffmpeg()
    completed = subprocess.run(["ffmpeg", "-y", *args], capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "ffmpeg execution failed.")


def _copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def _resolve_yt_dlp_binary() -> Path:
    candidates = [
        ROOT_DIR / ".venv" / "Scripts" / "yt-dlp.exe",
        ROOT_DIR / ".venv" / "bin" / "yt-dlp",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    resolved = shutil.which("yt-dlp") or shutil.which("yt-dlp.exe")
    if resolved:
        return Path(resolved)
    raise RuntimeError("yt-dlp executable not found.")


def _cleanup_partial_downloads(destination: Path, stem: str) -> None:
    for candidate in destination.glob(f"{stem}*"):
        if candidate.suffix.lower() in {".part", ".tmp", ".webm", ".m4a"}:
            candidate.unlink(missing_ok=True)


def download_episode_audio(
    episode: Episode,
    destination: Path,
    interrupt_event: threading.Event | None = None,
) -> Path:
    require_ffmpeg()
    if not YOUTUBE_VIDEO_ID_RE.fullmatch(episode.youtube_id):
        raise RuntimeError(
            f"Episode {episode.sort_index} has an invalid YouTube video id: {episode.youtube_id}. "
            "Please rediscover this project from a valid seed URL."
        )
    destination.mkdir(parents=True, exist_ok=True)
    stem = f"{episode.sort_index:03d}-{episode.youtube_id}"
    output_template = str(destination / f"{stem}.%(ext)s")
    process = subprocess.Popen(
        [
            str(_resolve_yt_dlp_binary()),
            episode.source_url,
            "-f",
            "bestaudio/best",
            "--no-playlist",
            "--retries",
            "5",
            "--fragment-retries",
            "5",
            "-o",
            output_template,
            "-x",
            "--audio-format",
            "wav",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    while True:
        if interrupt_event and interrupt_event.is_set():
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            _cleanup_partial_downloads(destination, stem)
            raise InterruptedError(f"Download interrupted for episode {episode.id}")

        if process.poll() is not None:
            break
        time.sleep(0.2)

    if process.returncode != 0:
        _cleanup_partial_downloads(destination, stem)
        raise RuntimeError(f"yt-dlp exited with code {process.returncode}")

    wav_path = destination / f"{stem}.wav"
    if not wav_path.exists():
        raise RuntimeError(f"Audio output not found after download: {wav_path.name}")
    return wav_path


def standardize_audio(input_path: Path, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _run_ffmpeg(
        [
            "-i",
            str(input_path),
            "-vn",
            "-ac",
            str(SEGMENT_CHANNELS),
            "-ar",
            str(SEGMENT_SAMPLE_RATE),
            "-sample_fmt",
            "s16",
            "-af",
            "loudnorm=I=-16:LRA=11:TP=-1.5",
            str(output_path),
        ]
    )
    return output_path


def separate_vocals(input_path: Path, output_path: Path) -> tuple[Path, str]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    demucs_cmd = shutil.which("demucs")
    if demucs_cmd:
        target_dir = output_path.parent / "demucs_tmp"
        target_dir.mkdir(parents=True, exist_ok=True)
        completed = subprocess.run(
            [demucs_cmd, "--two-stems=vocals", "-o", str(target_dir), str(input_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode == 0:
            vocal_candidate = next(target_dir.rglob("vocals.wav"), None)
            if vocal_candidate:
                _copy(vocal_candidate, output_path)
                return output_path, "demucs"
    _copy(input_path, output_path)
    return output_path, "passthrough"


def denoise_audio(input_path: Path, output_path: Path) -> tuple[Path, str]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        _run_ffmpeg(["-i", str(input_path), "-af", "afftdn=nf=-25", str(output_path)])
        return output_path, "ffmpeg_afftdn"
    except Exception:
        _copy(input_path, output_path)
        return output_path, "passthrough"


def load_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as handle:
        sample_rate = handle.getframerate()
        sample_width = handle.getsampwidth()
        channels = handle.getnchannels()
        frames = handle.readframes(handle.getnframes())
    if sample_width != SEGMENT_SAMPLE_WIDTH:
        raise RuntimeError("Only 16-bit PCM WAV is supported.")
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    return audio, sample_rate


def get_wav_duration(path: Path) -> float:
    audio, sample_rate = load_wav(path)
    return len(audio) / sample_rate if sample_rate else 0.0


def write_wav(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())


def _frame_rms(audio: np.ndarray, frame_size: int, hop_size: int) -> np.ndarray:
    if len(audio) < frame_size:
        return np.array([float(np.sqrt(np.mean(np.square(audio))) if len(audio) else 0.0)], dtype=np.float32)
    frames = []
    for start in range(0, len(audio) - frame_size + 1, hop_size):
        frame = audio[start : start + frame_size]
        frames.append(float(np.sqrt(np.mean(np.square(frame)))))
    return np.array(frames, dtype=np.float32)


def detect_speech_regions(audio: np.ndarray, sample_rate: int) -> list[tuple[float, float]]:
    frame_size = max(int(sample_rate * 0.03), 1)
    hop_size = max(int(sample_rate * 0.015), 1)
    rms = _frame_rms(audio, frame_size, hop_size)
    if not len(rms):
        return []

    base = float(np.percentile(rms, 60))
    threshold = max(base * 0.45, 0.01)
    mask = rms > threshold

    bridge = max(int(0.25 / 0.015), 1)
    for idx in range(1, len(mask) - 1):
        if not mask[idx]:
            left = mask[max(0, idx - bridge) : idx]
            right = mask[idx + 1 : min(len(mask), idx + 1 + bridge)]
            if left.any() and right.any():
                mask[idx] = True

    regions: list[tuple[float, float]] = []
    start_idx: int | None = None
    for idx, value in enumerate(mask):
        if value and start_idx is None:
            start_idx = idx
        elif not value and start_idx is not None:
            start_sec = start_idx * hop_size / sample_rate
            end_sec = (idx * hop_size + frame_size) / sample_rate
            regions.append((start_sec, end_sec))
            start_idx = None
    if start_idx is not None:
        regions.append((start_idx * hop_size / sample_rate, len(audio) / sample_rate))

    merged: list[tuple[float, float]] = []
    for start_sec, end_sec in regions:
        if end_sec - start_sec < 0.5:
            continue
        if merged and start_sec - merged[-1][1] < 0.2:
            merged[-1] = (merged[-1][0], end_sec)
        else:
            merged.append((start_sec, min(end_sec, len(audio) / sample_rate)))

    final: list[tuple[float, float]] = []
    for start_sec, end_sec in merged:
        if end_sec - start_sec <= 12.0:
            final.append((start_sec, end_sec))
            continue
        cursor = start_sec
        while cursor < end_sec:
            next_stop = min(cursor + 10.0, end_sec)
            final.append((cursor, next_stop))
            cursor = next_stop
    return final


def _spectral_stats(audio: np.ndarray, sample_rate: int) -> list[float]:
    if len(audio) < 512:
        audio = np.pad(audio, (0, max(0, 512 - len(audio))))
    frame_size = 512
    hop = 256
    frequencies = np.fft.rfftfreq(frame_size, 1 / sample_rate)
    centroids: list[float] = []
    bandwidths: list[float] = []
    rolloffs: list[float] = []
    for start in range(0, len(audio) - frame_size + 1, hop):
        frame = audio[start : start + frame_size] * np.hanning(frame_size)
        spectrum = np.abs(np.fft.rfft(frame)) + 1e-8
        magnitude_sum = spectrum.sum()
        centroid = float((frequencies * spectrum).sum() / magnitude_sum)
        variance = float((((frequencies - centroid) ** 2) * spectrum).sum() / magnitude_sum)
        cumulative = np.cumsum(spectrum)
        rolloff_idx = int(np.searchsorted(cumulative, cumulative[-1] * 0.85))
        centroids.append(centroid)
        bandwidths.append(math.sqrt(max(variance, 0.0)))
        rolloffs.append(float(frequencies[min(rolloff_idx, len(frequencies) - 1)]))
    if not centroids:
        return [0.0] * 6
    return [
        float(np.mean(centroids) / sample_rate),
        float(np.std(centroids) / sample_rate),
        float(np.mean(bandwidths) / sample_rate),
        float(np.std(bandwidths) / sample_rate),
        float(np.mean(rolloffs) / sample_rate),
        float(np.std(rolloffs) / sample_rate),
    ]


def compute_embedding_from_samples(audio: np.ndarray, sample_rate: int) -> list[float]:
    if len(audio) == 0:
        return [0.0] * 16
    rms = float(np.sqrt(np.mean(np.square(audio))))
    abs_audio = np.abs(audio)
    zcr = float(np.mean(np.abs(np.diff(np.sign(audio)))) / 2.0)
    quantiles = [float(np.quantile(abs_audio, q)) for q in (0.25, 0.5, 0.75, 0.9)]
    spectral = _spectral_stats(audio, sample_rate)
    clip = audio[: min(len(audio), sample_rate * 2)]
    autocorr = np.correlate(clip, clip, mode="full")
    autocorr = autocorr[len(autocorr) // 2 :]
    pitch_strength = (
        float(np.max(autocorr[1 : min(len(autocorr), sample_rate // 50 + 1)]) / (autocorr[0] + 1e-8))
        if len(autocorr) > 1
        else 0.0
    )
    return [
        float(len(audio) / sample_rate / 10.0),
        rms,
        float(np.std(audio)),
        zcr,
        float(np.max(abs_audio)),
        float(np.mean(abs_audio)),
        *quantiles,
        *spectral,
        pitch_strength,
    ]


def compute_embedding(path: Path) -> list[float]:
    audio, sample_rate = load_wav(path)
    return compute_embedding_from_samples(audio, sample_rate)


def cosine_similarity(left: Iterable[float] | None, right: Iterable[float] | None) -> float:
    if left is None or right is None:
        return 0.0
    left_arr = np.array(list(left), dtype=np.float32)
    right_arr = np.array(list(right), dtype=np.float32)
    left_norm = float(np.linalg.norm(left_arr))
    right_norm = float(np.linalg.norm(right_arr))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    cosine = float(np.dot(left_arr, right_arr) / (left_norm * right_norm))
    return max(0.0, min(1.0, (cosine + 1.0) / 2.0))


def score_segment(audio: np.ndarray, sample_rate: int, match_score: float) -> tuple[float, str]:
    duration = len(audio) / sample_rate if sample_rate else 0.0
    clipping = float(np.mean(np.abs(audio) > 0.98))
    rms = float(np.sqrt(np.mean(np.square(audio)))) if len(audio) else 0.0
    frame_size = max(int(sample_rate * 0.03), 1)
    hop = max(int(sample_rate * 0.015), 1)
    rms_frames = _frame_rms(audio, frame_size, hop)
    silence_ratio = float(np.mean(rms_frames < max(np.percentile(rms_frames, 60) * 0.35, 0.008))) if len(rms_frames) else 1.0
    duration_bonus = min(duration / 3.0, 1.0)
    energy_bonus = min(rms / 0.12, 1.0)
    clarity = max(0.0, 1.0 - silence_ratio)
    score = 40.0 * match_score + 20.0 * duration_bonus + 20.0 * energy_bonus + 15.0 * clarity - 50.0 * clipping
    score = max(0.0, min(100.0, score))
    if score >= 85:
        grade = "A"
    elif score >= 70:
        grade = "B"
    elif score >= 55:
        grade = "C"
    else:
        grade = "D"
    return score, grade


def rebuild_character_embedding(db: Session, character: CharacterProfile) -> None:
    vectors = [np.array(ref.embedding_json, dtype=np.float32) for ref in character.references if ref.embedding_json]
    if not vectors:
        character.embedding_json = None
        return
    character.embedding_json = np.mean(vectors, axis=0).tolist()


@dataclass(slots=True)
class EpisodeProcessResult:
    segment_count: int
    provider_notes: dict[str, str]


def process_episode(db: Session, project: Project, episode: Episode) -> EpisodeProcessResult:
    dirs = ensure_project_dirs(project.id)
    raw_dir = dirs["raw"]
    processed_dir = dirs["processed"] / f"episode-{episode.id:04d}"
    segments_dir = dirs["segments"] / f"episode-{episode.id:04d}"
    processed_dir.mkdir(parents=True, exist_ok=True)
    segments_dir.mkdir(parents=True, exist_ok=True)

    existing_raw_path = Path(episode.raw_audio_path) if episode.raw_audio_path else None
    if existing_raw_path and existing_raw_path.exists():
        raw_path = existing_raw_path
    else:
        raw_path = download_episode_audio(episode, raw_dir)
    episode.raw_audio_path = str(raw_path.resolve())
    episode.download_status = "done"

    normalized_path = processed_dir / "normalized.wav"
    standardize_audio(raw_path, normalized_path)
    episode.normalized_audio_path = str(normalized_path.resolve())

    vocals_path, separate_provider = separate_vocals(normalized_path, processed_dir / "vocals.wav")
    episode.vocals_audio_path = str(vocals_path.resolve())

    denoised_path, denoise_provider = denoise_audio(vocals_path, processed_dir / "denoised.wav")
    episode.denoised_audio_path = str(denoised_path.resolve())

    db.execute(delete(Segment).where(Segment.episode_id == episode.id))
    db.flush()

    audio, sample_rate = load_wav(denoised_path)
    regions = detect_speech_regions(audio, sample_rate)
    count = 0
    for idx, (start_sec, end_sec) in enumerate(regions, start=1):
        start_frame = int(start_sec * sample_rate)
        end_frame = int(end_sec * sample_rate)
        clip = audio[start_frame:end_frame]
        if len(clip) == 0:
            continue
        segment_path = segments_dir / f"segment-{idx:04d}.wav"
        write_wav(segment_path, clip, sample_rate)
        db.add(
            Segment(
                project_id=project.id,
                episode_id=episode.id,
                file_path=str(segment_path.resolve()),
                start_seconds=float(start_sec),
                end_seconds=float(end_sec),
                duration_seconds=float(end_sec - start_sec),
                embedding_json=compute_embedding_from_samples(clip, sample_rate),
            )
        )
        count += 1

    episode.process_status = "segmented"
    return EpisodeProcessResult(segment_count=count, provider_notes={"separate": separate_provider, "denoise": denoise_provider})


def identify_project_segments(db: Session, project: Project) -> None:
    characters = db.scalars(select(CharacterProfile).where(CharacterProfile.project_id == project.id)).all()
    embeddings = {character.id: character.embedding_json for character in characters if character.embedding_json}
    segments = db.scalars(
        select(Segment).where(Segment.project_id == project.id, Segment.is_active.is_(True)).order_by(Segment.episode_id, Segment.start_seconds)
    ).all()

    for segment in segments:
        best_character: CharacterProfile | None = None
        best_score = 0.0
        second_score = 0.0
        for character in characters:
            similarity = cosine_similarity(segment.embedding_json, embeddings.get(character.id))
            if similarity >= best_score:
                second_score = best_score
                best_score = similarity
                best_character = character
            elif similarity > second_score:
                second_score = similarity

        segment.match_score = best_score
        if best_character is None:
            segment.predicted_character_id = None
            segment.assigned_character_id = None
            segment.review_state = ReviewState.REJECTED.value
            segment.quality_score = 0.0
            segment.quality_grade = "D"
            continue

        segment.predicted_character_id = best_character.id
        clip_audio, sample_rate = load_wav(Path(segment.file_path))
        quality_score, grade = score_segment(clip_audio, sample_rate, best_score)
        segment.quality_score = quality_score
        segment.quality_grade = grade
        margin = best_score - second_score

        if best_score >= best_character.threshold_accept and margin >= 0.03 and grade in {"A", "B"}:
            segment.assigned_character_id = best_character.id
            segment.review_state = ReviewState.ACCEPTED.value
        elif best_score < best_character.threshold_review or grade == "D":
            segment.assigned_character_id = None
            segment.review_state = ReviewState.REJECTED.value
        else:
            segment.assigned_character_id = best_character.id
            segment.review_state = ReviewState.NEEDS_REVIEW.value


def trim_segment_audio(segment: Segment, start_offset: float, end_offset: float) -> Segment:
    if end_offset <= start_offset:
        raise ValueError("End offset must be greater than start offset.")
    source = Path(segment.file_path)
    audio, sample_rate = load_wav(source)
    start_frame = int(start_offset * sample_rate)
    end_frame = int(end_offset * sample_rate)
    clip = audio[start_frame:end_frame]
    if len(clip) == 0:
        raise ValueError("The trim range does not contain valid audio.")
    absolute_start = segment.start_seconds + start_offset
    write_wav(source, clip, sample_rate)
    segment.start_seconds = absolute_start
    segment.end_seconds = absolute_start + len(clip) / sample_rate
    segment.duration_seconds = len(clip) / sample_rate
    segment.embedding_json = compute_embedding_from_samples(clip, sample_rate)
    segment.notes = "manual_trim"
    return segment


def split_segment_audio(db: Session, segment: Segment, split_offset: float) -> Segment:
    if split_offset <= 0 or split_offset >= segment.duration_seconds:
        raise ValueError("Split offset must be inside the segment.")
    source = Path(segment.file_path)
    audio, sample_rate = load_wav(source)
    split_frame = int(split_offset * sample_rate)
    left = audio[:split_frame]
    right = audio[split_frame:]
    if len(left) == 0 or len(right) == 0:
        raise ValueError("Split result is empty.")

    write_wav(source, left, sample_rate)
    right_path = source.with_name(f"{source.stem}-part2.wav")
    write_wav(right_path, right, sample_rate)

    original_start = segment.start_seconds
    segment.end_seconds = original_start + len(left) / sample_rate
    segment.duration_seconds = len(left) / sample_rate
    segment.embedding_json = compute_embedding_from_samples(left, sample_rate)
    segment.notes = "manual_split"

    new_segment = Segment(
        project_id=segment.project_id,
        episode_id=segment.episode_id,
        predicted_character_id=segment.predicted_character_id,
        assigned_character_id=segment.assigned_character_id,
        file_path=str(right_path.resolve()),
        start_seconds=segment.end_seconds,
        end_seconds=segment.end_seconds + len(right) / sample_rate,
        duration_seconds=len(right) / sample_rate,
        match_score=segment.match_score,
        embedding_json=compute_embedding_from_samples(right, sample_rate),
        quality_score=segment.quality_score,
        quality_grade=segment.quality_grade,
        review_state=segment.review_state,
        notes="manual_split",
    )
    db.add(new_segment)
    return new_segment


def merge_segments_audio(db: Session, segments: list[Segment]) -> Segment:
    ordered = sorted(segments, key=lambda item: item.start_seconds)
    base = ordered[0]
    sample_rate = SEGMENT_SAMPLE_RATE
    merged_audio = []
    for segment in ordered:
        audio, sample_rate = load_wav(Path(segment.file_path))
        merged_audio.append(audio)
    combined = np.concatenate(merged_audio)
    write_wav(Path(base.file_path), combined, sample_rate)
    base.start_seconds = ordered[0].start_seconds
    base.end_seconds = ordered[-1].end_seconds
    base.duration_seconds = len(combined) / sample_rate
    base.embedding_json = compute_embedding_from_samples(combined, sample_rate)
    base.notes = "manual_merge"
    for segment in ordered[1:]:
        segment.is_active = False
        segment.notes = f"merged_into_{base.id}"
        db.add(segment)
    return base


def create_export_bundle(db: Session, project: Project) -> ExportBundle:
    dirs = ensure_project_dirs(project.id)
    next_index = len(project.exports) + 1
    export_dir = dirs["exports"] / f"export-{next_index:03d}"
    manifest_dir = dirs["manifests"]
    export_dir.mkdir(parents=True, exist_ok=True)
    manifest_dir.mkdir(parents=True, exist_ok=True)

    accepted_segments = db.scalars(
        select(Segment).where(
            Segment.project_id == project.id,
            Segment.is_active.is_(True),
            Segment.assigned_character_id.is_not(None),
            Segment.review_state != ReviewState.REJECTED.value,
        )
    ).all()

    rows = []
    for segment in accepted_segments:
        character_key = slugify(str(segment.assigned_character_id))
        target_dir = export_dir / character_key
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / Path(segment.file_path).name
        _copy(Path(segment.file_path), target_path)
        rows.append(
            {
                "segment_id": segment.id,
                "episode_id": segment.episode_id,
                "character_id": segment.assigned_character_id,
                "source_start": segment.start_seconds,
                "source_end": segment.end_seconds,
                "duration_seconds": segment.duration_seconds,
                "quality_grade": segment.quality_grade,
                "quality_score": segment.quality_score,
                "review_state": segment.review_state,
                "export_path": str(target_path.resolve()),
            }
        )

    manifest_path = manifest_dir / f"project-{project.id:04d}-manifest.json"
    csv_path = manifest_dir / f"project-{project.id:04d}-segments.csv"
    manifest_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        fieldnames = list(rows[0].keys()) if rows else ["segment_id", "character_id", "export_path"]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    bundle = ExportBundle(
        project_id=project.id,
        export_dir=str(export_dir.resolve()),
        manifest_path=str(manifest_path.resolve()),
        csv_path=str(csv_path.resolve()),
    )
    db.add(bundle)
    return bundle
