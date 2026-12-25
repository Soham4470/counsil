"""AI Council application: FastAPI backend serving the dashboard and API.

Run:
    uvicorn app:app --host 0.0.0.0 --port 8000
or in development:
    python app.py

Endpoints
    GET    /                          dashboard.html
    GET    /api/health                service, database, and live Ollama status
    GET    /api/db/summary            SQLite table counts and evaluation snapshot
    GET    /api/debates               list stored debates
    GET    /api/debates/{id}          one debate with rounds, turns, claims, graph, report
    GET    /api/debates/{id}/export   export report as Markdown or JSON
    DELETE /api/debates/{id}          delete a stored debate
    POST   /api/debates               run a debate (backend=simulation | ollama)
    GET    /api/lab                   Evaluation Lab results (simulated)
    POST   /api/lab/run               re-run the Lab simulation with seed & shared_bias_rho
"""

from __future__ import annotations

import json
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from council import db
from council.demo import AGENTS, DEMO
from council.eval_lab import SHARED_BIAS_RHO, run_lab
from council.llm import DEFAULT_OLLAMA_MODEL, DEFAULT_OLLAMA_URL, check_ollama_status

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DB_PATH = DATA / "council.sqlite"
DASHBOARD = ROOT / "dashboard.html"


def _ensure_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = db.connect(DB_PATH)
    try:
        db.init_db(conn)
        if db.table_counts(conn)["debates"] == 0:
            db.persist_demo_debate(
                conn,
                DEMO,
                AGENTS,
                backend="simulation",
                simulated=True,
                model=None,
            )
    finally:
        conn.close()


def _load_lab() -> dict:
    cached = DATA / "results.json"
    if cached.exists():
        data = json.loads(cached.read_text(encoding="utf-8"))
        if "lab" in data:
            return data["lab"]
    return run_lab()


def _slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].rstrip("-") or "debate"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _ensure_db()
    yield


app = FastAPI(
    title="AI Council",
    version="0.3.0",
    description="Explainable multi-agent decision intelligence platform.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

if DATA.exists():
    app.mount("/data", StaticFiles(directory=str(DATA)), name="data")

    app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")


class DebateRequest(BaseModel):
    question: str = Field(..., min_length=5, max_length=500)
    options: list[str] = Field(
        default_factory=lambda: ["Option A", "Option B"], min_length=2, max_length=6
    )
    context: str = Field("", max_length=2000)
    rounds: int = Field(2, ge=1, le=4)
    backend: Literal["simulation", "ollama"] = "simulation"
    model: str = DEFAULT_OLLAMA_MODEL
    ollama_url: str = DEFAULT_OLLAMA_URL


class LabRequest(BaseModel):
    seed: int = Field(20261224, ge=0, le=2_147_483_647)
    shared_bias_rho: float = Field(SHARED_BIAS_RHO, ge=0.0, le=0.8)
    persist: bool = False


@app.get("/", include_in_schema=False)
def index():
    if not DASHBOARD.exists():
        raise HTTPException(503, "dashboard.html missing; run python run_sim.py first")
    return FileResponse(DASHBOARD, media_type="text/html")


@app.get("/api/health")
def health(
    probe_ollama: bool = Query(True, description="Probe the configured Ollama server")
):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        counts = db.table_counts(conn)
    finally:
        conn.close()

    ollama = (
        check_ollama_status(DEFAULT_OLLAMA_URL, timeout=0.6)
        if probe_ollama
        else {
            "available": False,
            "url": DEFAULT_OLLAMA_URL,
            "models": [],
            "error": "skipped",
        }
    )
    return {
        "status": "ok",
        "version": app.version,
        "backend_default": "ollama" if ollama["available"] else "simulation",
        "simulation_only": not ollama["available"],
        "ollama_url": ollama["url"],
        "ollama_available": ollama["available"],
        "ollama_models": ollama["models"],
        "ollama_default_model": DEFAULT_OLLAMA_MODEL,
        "db_counts": counts,
    }


@app.get("/api/db/summary")
def db_summary():
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        counts = db.table_counts(conn)
        debates = db.list_debates_summary(conn)
        eval_rows = conn.execute(
            "SELECT condition, COUNT(*) AS items, ROUND(AVG(objective), 4) AS accuracy, "
            "ROUND(AVG(evidence_q), 4) AS evidence_q, ROUND(AVG(contradiction_q), 4) AS contradiction_q, "
            "ROUND(AVG(coverage), 4) AS coverage, ROUND(AVG(reasoning_q), 4) AS reasoning_q, "
            "ROUND(AVG(tokens), 0) AS tokens, ROUND(AVG(seconds), 1) AS seconds "
            "FROM evaluations GROUP BY condition ORDER BY condition"
        ).fetchall()
    finally:
        conn.close()
    return {
        "db_path": str(DB_PATH.name),
        "counts": counts,
        "debates": debates,
        "evaluations_by_condition": [dict(r) for r in eval_rows],
    }


@app.get("/api/debates")
def list_debates():
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        debates = db.list_debates_summary(conn)
    finally:
        conn.close()
    return {"debates": debates}


@app.get("/api/debates/{debate_id}")
def get_debate(debate_id: int):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        record = db.load_debate(conn, debate_id)
    finally:
        conn.close()
    if record is None:
        raise HTTPException(404, "debate not found")
    return record


@app.get("/api/debates/{debate_id}/export")
def export_debate(
    debate_id: int,
    format: Literal["markdown", "json"] = Query("markdown"),
):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        record = db.load_debate(conn, debate_id)
    finally:
        conn.close()
    if record is None:
        raise HTTPException(404, "debate not found")

    slug = _slugify(record["question"])
    if format == "json":
        return JSONResponse(
            content=record,
            headers={
                "Content-Disposition": f'attachment; filename="ai-council-{debate_id}-{slug}.json"'
            },
        )
    md = db.export_debate_markdown(record)
    return PlainTextResponse(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="ai-council-{debate_id}-{slug}.md"'
        },
    )


@app.delete("/api/debates/{debate_id}")
def delete_debate(debate_id: int):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        deleted = db.delete_debate(conn, debate_id)
    finally:
        conn.close()
    if not deleted:
        raise HTTPException(404, "debate not found")
    return {"deleted": True, "debate_id": debate_id}


@app.post("/api/debates")
def create_debate(req: DebateRequest):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        if req.backend == "simulation":
            if req.question.strip().lower() != DEMO["question"].strip().lower():
                raise HTTPException(
                    422,
                    "Simulation mode only replays the built-in demo question. "
                    "Use backend='ollama' for a live debate on a new question.",
                )
            debate_id = db.persist_demo_debate(
                conn,
                DEMO,
                AGENTS,
                backend="simulation",
                simulated=True,
                model=None,
            )
            return {
                "debate_id": debate_id,
                "backend": "simulation",
                "simulated": True,
                "record": db.load_debate(conn, debate_id),
            }

        # backend == "ollama"
        from council.llm import OllamaBackend
        from council.orchestrator import run_council

        clean_options = [o.strip() for o in req.options if o.strip()]
        if len(clean_options) < 2:
            raise HTTPException(422, "Provide at least two non-empty options.")

        backend = OllamaBackend(model=req.model, url=req.ollama_url)
        try:
            debate = run_council(
                req.question.strip(),
                clean_options,
                req.context.strip(),
                backend,
                rounds=req.rounds,
            )
        except Exception as exc:
            raise HTTPException(503, f"Ollama backend failed: {exc}") from exc

        debate_id = db.persist_demo_debate(
            conn,
            debate,
            AGENTS,
            backend="ollama",
            simulated=False,
            model=req.model,
            user_name="local_user",
        )
        return {
            "debate_id": debate_id,
            "backend": "ollama",
            "simulated": False,
            "model": req.model,
            "record": db.load_debate(conn, debate_id),
        }
    finally:
        conn.close()


@app.get("/api/lab")
def get_lab():
    return _load_lab()


@app.post("/api/lab/run")
def run_lab_endpoint(req: LabRequest):
    lab = run_lab(seed=req.seed, shared_bias_rho=req.shared_bias_rho)
    if req.persist:
        _ensure_db()
        conn = db.connect(DB_PATH)
        try:
            db.persist_lab_evaluations(conn, lab, replace_existing=True)
        finally:
            conn.close()
    return lab


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8000)
