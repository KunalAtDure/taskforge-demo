"""TaskForge control plane: FastAPI app."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.agents.registry import seed_agent_configs
from app.api.routes import router
from app.config import REPO_ROOT
from app.models.db import Run, init_db, session, utcnow
from app.orchestrator.states import ACTIVE


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_agent_configs()
    # Runs interrupted by a restart cannot resume safely: mark them for a human.
    with session() as db:
        for run in db.query(Run).filter(Run.state.in_(ACTIVE)):
            run.state, run.error, run.finished_at = "failed", "Interrupted by a server restart", utcnow()
        db.commit()
    yield


app = FastAPI(title="TaskForge", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router)

DIST = REPO_ROOT / "frontend" / "dist"
if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        candidate = DIST / path
        if path and candidate.is_file() and Path(DIST) in candidate.resolve().parents:
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html")
