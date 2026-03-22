from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import router
from app.core.config import DATA_DIR, ensure_runtime_dirs
from app.core.events import EventManager
from app.db import SessionLocal, init_db
from app.services.jobs import JobRunner, recover_incomplete_work, set_job_runner


ensure_runtime_dirs()
init_db()
recover_incomplete_work(SessionLocal)

event_manager = EventManager()
job_runner = JobRunner(event_manager)
job_runner.configure(SessionLocal)
set_job_runner(job_runner)

FRONTEND_DIST_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"
FRONTEND_INDEX = FRONTEND_DIST_DIR / "index.html"

app = FastAPI(title="Character Audio Processor", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
app.mount("/media", StaticFiles(directory=str(DATA_DIR.resolve())), name="media")
if (FRONTEND_DIST_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str((FRONTEND_DIST_DIR / "assets").resolve())), name="frontend-assets")


@app.on_event("startup")
async def on_startup() -> None:
    event_manager.attach_loop(asyncio.get_running_loop())
    job_runner.start()


@app.on_event("shutdown")
async def on_shutdown() -> None:
    job_runner.stop()


@app.websocket("/ws/jobs")
async def jobs_websocket(websocket: WebSocket) -> None:
    await event_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await event_manager.disconnect(websocket)


def ensure_frontend_bundle() -> None:
    if not FRONTEND_INDEX.exists():
        raise HTTPException(status_code=404, detail="Frontend bundle not found. Run `npm run build` in frontend first.")


@app.get("/", include_in_schema=False)
async def serve_frontend_index() -> FileResponse:
    ensure_frontend_bundle()
    return FileResponse(FRONTEND_INDEX)


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_frontend_app(full_path: str) -> FileResponse:
    blocked_prefixes = ("api", "media", "assets", "ws", "docs", "redoc", "openapi.json")
    if full_path.startswith(blocked_prefixes):
        raise HTTPException(status_code=404, detail="Not found")
    ensure_frontend_bundle()
    return FileResponse(FRONTEND_INDEX)
