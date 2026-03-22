# Character Audio Processor

Local single-user workflow for building character voice datasets from public YouTube anime episodes.

Stack:

- Backend: FastAPI + SQLite + background worker
- Frontend: React + Vite
- Runtime storage: `runtime_data/`

Main flow:

1. Create a project from one YouTube episode URL.
2. Discover full-season candidates from the same playlist or channel.
3. Download audio only.
4. Normalize, denoise, segment, embed, identify, and score clips.
5. Create characters and upload reference audio.
6. Review clips in the web UI, trim, split, merge, reassign, and regrade.
7. Export accepted clips plus `manifest.json` and `segments.csv`.

## Implemented in this repo

- Project, episode, job, character, reference-audio, segment, and export models
- REST API for project creation, discovery, pipeline runs, character management, segment review, and export
- WebSocket updates for job progress
- `yt-dlp` based episode discovery and audio download
- `ffmpeg` based audio normalization and denoise
- Energy-based speech segmentation
- Lightweight heuristic speaker embedding and matching
- React dashboard with project controls, job feed, character upload, clip table, and waveform editor

## Current provider behavior

- Vocal separation: tries `demucs` first, otherwise falls back to passthrough
- Denoise: uses `ffmpeg afftdn`
- Speaker matching: uses a lightweight heuristic embedding in `backend/app/services/audio.py`

This is a working architecture prototype. For higher-quality production results, replace the default providers with:

- Demucs or UVR for separation
- DeepFilterNet for denoise
- Silero VAD for segmentation
- SpeechBrain ECAPA or similar for speaker embedding

## Folder layout

```text
backend/
frontend/
runtime_data/
```

## Requirements

- Python 3.12+
- Node.js 20+
- `ffmpeg` available on `PATH`
- Optional: `demucs`

## Backend startup

```powershell
cd backend
python -m venv ..\.venv
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Frontend startup

```powershell
cd frontend
npm install
npm run dev
```

Default URLs:

- Frontend: [http://127.0.0.1:5173](http://127.0.0.1:5173)
- Backend: [http://127.0.0.1:8000](http://127.0.0.1:8000)

Optional frontend API override:

```powershell
$env:VITE_API_BASE_URL="http://127.0.0.1:8000/api"
```

## Key endpoints

- `POST /api/projects`
- `POST /api/projects/{id}/discover`
- `POST /api/projects/{id}/pipeline`
- `GET /api/projects/{id}/episodes`
- `POST /api/projects/{id}/characters`
- `POST /api/characters/{id}/references`
- `GET /api/projects/{id}/segments`
- `PATCH /api/segments/{id}`
- `POST /api/segments/{id}/trim`
- `POST /api/segments/{id}/split`
- `POST /api/segments/merge`
- `POST /api/projects/{id}/export`
- `GET /api/projects/{id}/exports`
- `WS /ws/jobs`

## Current limitations

- Discovery is limited to same-playlist or same-channel flows
- The default speaker identification is heuristic, not production-grade
- Without `ffmpeg`, normalization, reference conversion, denoise, and clip editing will fail
