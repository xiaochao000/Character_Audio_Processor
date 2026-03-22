from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Episode, Project

try:
    import yt_dlp
except Exception:  # pragma: no cover
    yt_dlp = None


EPISODE_RE = re.compile(
    r"(?:\b(?:ep|episode)\s*0*(\d{1,4})\b|第\s*0*(\d{1,4})\s*集|\b0*(\d{1,4})\s*话\b)",
    re.IGNORECASE,
)
NOISE_RE = re.compile(r"[\[\(【（].*?[\]\)】）]")
IGNORE_KEYWORDS = {
    "pv",
    "trailer",
    "clip",
    "teaser",
    "op",
    "ed",
    "预告",
    "花絮",
    "番外",
    "合集",
}


@dataclass(slots=True)
class CandidateEpisode:
    youtube_id: str
    title: str
    source_url: str
    playlist_id: str | None
    channel_id: str | None
    duration: int
    sort_index: int
    metadata: dict[str, Any]


def _youtube_dl() -> "yt_dlp.YoutubeDL":
    if yt_dlp is None:
        raise RuntimeError("yt-dlp is not installed.")
    return yt_dlp.YoutubeDL(
        {
            "quiet": True,
            "skip_download": True,
            "extract_flat": True,
            "noplaylist": False,
            "ignoreerrors": True,
        }
    )


def _youtube_seed_dl() -> "yt_dlp.YoutubeDL":
    if yt_dlp is None:
        raise RuntimeError("yt-dlp is not installed.")
    return yt_dlp.YoutubeDL(
        {
            "quiet": True,
            "skip_download": True,
            "noplaylist": True,
            "extract_flat": False,
            "ignoreerrors": True,
        }
    )


def _parse_episode_number(title: str) -> int | None:
    match = EPISODE_RE.search(title)
    if not match:
        return None
    for group in match.groups():
        if group:
            return int(group)
    return None


def _normalize_series_hint(seed_title: str, anime_title: str | None) -> str:
    raw = anime_title or NOISE_RE.sub(" ", seed_title)
    raw = EPISODE_RE.sub(" ", raw)
    return " ".join(token for token in raw.replace("_", " ").split() if token)


def _looks_like_extra(title: str) -> bool:
    lowered = title.lower()
    return any(keyword in lowered for keyword in IGNORE_KEYWORDS)


def _title_similarity(anchor: str, title: str) -> int:
    anchor_terms = {term.lower() for term in anchor.split() if len(term) > 1}
    title_lower = title.lower()
    return sum(1 for term in anchor_terms if term in title_lower)


def _entry_to_candidate(entry: dict[str, Any], playlist_id: str | None, channel_id: str | None) -> CandidateEpisode | None:
    video_id = entry.get("id")
    title = entry.get("title")
    if not video_id or not title:
        return None
    sort_index = _parse_episode_number(title) or 9999
    return CandidateEpisode(
        youtube_id=video_id,
        title=title,
        source_url=f"https://www.youtube.com/watch?v={video_id}",
        playlist_id=playlist_id,
        channel_id=channel_id,
        duration=int(entry.get("duration") or 0),
        sort_index=sort_index,
        metadata={
            "uploader": entry.get("uploader"),
            "duration": entry.get("duration"),
            "webpage_url": entry.get("webpage_url"),
        },
    )


def _collect_candidate_entries(project: Project) -> tuple[dict[str, Any], list[CandidateEpisode]]:
    with _youtube_seed_dl() as seed_ydl:
        seed_info = seed_ydl.extract_info(project.seed_url, download=False)
        if not seed_info:
            raise RuntimeError("Cannot resolve the seed episode.")

    original_url = seed_info.get("original_url") or project.seed_url
    parsed_query = parse_qs(urlparse(original_url).query)
    playlist_id = parsed_query.get("list", [None])[0] or seed_info.get("playlist_id")
    channel_id = seed_info.get("channel_id")

    with _youtube_dl() as ydl:
        candidates: list[CandidateEpisode] = []

        if playlist_id:
            playlist_info = ydl.extract_info(f"https://www.youtube.com/playlist?list={playlist_id}", download=False)
            for entry in playlist_info.get("entries") or []:
                candidate = _entry_to_candidate(entry, playlist_id=playlist_id, channel_id=channel_id)
                if candidate:
                    candidates.append(candidate)

        if not candidates and channel_id:
            channel_info = ydl.extract_info(f"https://www.youtube.com/channel/{channel_id}/videos", download=False)
            for entry in channel_info.get("entries") or []:
                candidate = _entry_to_candidate(entry, playlist_id=playlist_id, channel_id=channel_id)
                if candidate:
                    candidates.append(candidate)

        if not candidates:
            candidate = _entry_to_candidate(seed_info, playlist_id=playlist_id, channel_id=channel_id)
            if candidate:
                candidates.append(candidate)

    return seed_info, candidates


def discover_episodes(db: Session, project: Project) -> list[Episode]:
    seed_info, raw_candidates = _collect_candidate_entries(project)
    series_hint = _normalize_series_hint(seed_info.get("title") or project.name, project.anime_title)

    grouped: dict[int, list[CandidateEpisode]] = defaultdict(list)
    for candidate in raw_candidates:
        if _looks_like_extra(candidate.title):
            continue
        if series_hint and _title_similarity(series_hint, candidate.title) == 0:
            continue
        grouped[candidate.sort_index].append(candidate)

    selected: list[CandidateEpisode] = []
    for sort_index, items in grouped.items():
        items.sort(key=lambda item: (_title_similarity(series_hint, item.title), item.duration), reverse=True)
        selected.append(items[0])
    selected.sort(key=lambda item: (item.sort_index, item.title))

    existing = db.scalars(select(Episode).where(Episode.project_id == project.id)).all()
    if existing:
        db.execute(delete(Episode).where(Episode.project_id == project.id))
        db.flush()

    episodes: list[Episode] = []
    for index, candidate in enumerate(selected, start=1):
        episode = Episode(
            project_id=project.id,
            youtube_id=candidate.youtube_id,
            title=candidate.title,
            source_url=candidate.source_url,
            playlist_id=candidate.playlist_id,
            channel_id=candidate.channel_id,
            sort_index=index if candidate.sort_index == 9999 else candidate.sort_index,
            metadata_json=candidate.metadata,
        )
        db.add(episode)
        episodes.append(episode)

    db.flush()
    return episodes
