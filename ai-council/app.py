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
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from council import db
from council.demo import AGENTS, DEMO
from council.eval_lab import SHARED_BIAS_RHO, run_lab
from council.llm import DEFAULT_OLLAMA_MODEL, DEFAULT_OLLAMA_URL, check_ollama_status
from council.providers import provider_status

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DB_PATH = DATA / "council.sqlite"
DASHBOARD = ROOT / "dashboard.html"
RUN_STATUS: dict[str, dict] = {}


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
    agents: list[str] = Field(default_factory=list, max_length=6)
    run_id: str | None = None


class AgentRequest(BaseModel):
    slug: str = Field(..., min_length=2, max_length=80)
    name: str = Field(..., min_length=2, max_length=120)
    role_prompt: str = Field(..., min_length=10, max_length=4000)
    provider: Literal["ollama", "openai", "gemini", "anthropic", "compatible"] = "ollama"
    model: str | None = Field(None, max_length=200)
    active: bool = True


class AgentSessionRequest(BaseModel):
    task: str = Field(..., min_length=5, max_length=10000)
    brief: str = Field("", max_length=20000)
    stack: str = Field("html_css_javascript", max_length=200)
    agents: list[str] = Field(default_factory=list, max_length=12)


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
        "providers": provider_status(),
        "db_counts": counts,
    }


@app.get("/api/providers")
def list_providers():
    return {"providers": provider_status()}


@app.post("/api/agent-sessions")
def create_agent_session(req: AgentSessionRequest):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        user_id = conn.execute(
            "SELECT id FROM users WHERE name=? ORDER BY id LIMIT 1",
            ("local_user",),
        ).fetchone()
        if user_id is None:
            cur = conn.execute("INSERT INTO users (name) VALUES (?)", ("local_user",))
            user_id = cur.lastrowid
        else:
            user_id = user_id["id"]

        cur = conn.execute(
            "INSERT INTO agent_sessions (user_id, task, brief_json, status) VALUES (?, ?, ?, ?)",
            (
                int(user_id),
                req.task.strip(),
                json.dumps({"brief": req.brief.strip(), "stack": req.stack.strip()}),
                "running",
            ),
        )
        session_id = int(cur.lastrowid)

        agent_rows = db.list_agents(conn)
        selected = set(req.agents)
        participants = [
            agent for agent in agent_rows
            if agent["active"] and agent["slug"] != "jury"
            and (not selected or agent["slug"] in selected)
        ]
        if not participants:
            raise HTTPException(422, "Select at least one active agent.")

        contributions: dict[str, dict] = {}
        from council.llm import OllamaBackend
        from council.providers import HostedBackend

        for agent in participants:
            system = (
                f"You are {agent['name']}, a software engineering agent. "
                f"{agent['role_prompt']} Propose a concrete implementation for the task. "
                'Return JSON with "plan" (list), "files" (object mapping safe relative paths to code), '
                '"risks" (list), "assumptions" (list), and "tests" (list).'
            )
            user = (
                f"Task: {req.task}\nBrief: {req.brief or 'None'}\n"
                f"Preferred stack: {req.stack}\n"
                "Do not include shell commands or instructions to delete files."
            )
            try:
                provider = str(agent.get("provider") or "ollama").lower()
                model = agent.get("model")
                backend = (
                    OllamaBackend(model=model or DEFAULT_OLLAMA_MODEL)
                    if provider == "ollama" or not model
                    else HostedBackend(provider=provider, model=str(model))
                )
                raw = backend.generate(system, user)
                text = raw.strip()
                if text.startswith("```"):
                    text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
                start, end = text.find("{"), text.rfind("}")
                data = json.loads(text[start:end + 1]) if start >= 0 and end > start else json.loads(text)
                contributions[agent["slug"]] = data
            except Exception as exc:
                contributions[agent["slug"]] = {
                    "error": str(exc),
                    "plan": [],
                    "files": {},
                    "risks": [f"Agent unavailable: {exc}"],
                    "assumptions": [],
                    "tests": [],
                }

        jury_row = next((a for a in agent_rows if a["slug"] == "jury"), None)
        jury_system = (
            "You are the Jury / Chief Software Architect. Combine the implementation proposals "
            "from all agents. Resolve conflicts, remove duplication, include only safe project "
            "files, and produce the best implementation. Return JSON with "
            '"summary", "plan" (list), "files" (object mapping safe relative paths to code), '
            '"risks" (list), "assumptions" (list), "tests" (list), "next_steps" (list).'
        )
        jury_user = (
            f"Task: {req.task}\nBrief: {req.brief or 'None'}\n"
            f"Agent proposals:\n{json.dumps(contributions, ensure_ascii=False)}"
        )
        try:
            if jury_row:
                provider = str(jury_row.get("provider") or "ollama").lower()
                model = jury_row.get("model")
                jury_backend = (
                    OllamaBackend(model=model or DEFAULT_OLLAMA_MODEL)
                    if provider == "ollama" or not model
                    else HostedBackend(provider=provider, model=str(model))
                )
            else:
                jury_backend = OllamaBackend()
            raw = jury_backend.generate(jury_system, jury_user)
            text = raw.strip()
            if text.startswith("```"):
                text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
            start, end = text.find("{"), text.rfind("}")
            result = json.loads(text[start:end + 1]) if start >= 0 and end > start else json.loads(text)
        except Exception as exc:
            result = {
                "summary": "The Jury could not synthesize a result.",
                "plan": [],
                "files": {},
                "risks": [str(exc)],
                "assumptions": [],
                "tests": [],
                "next_steps": ["Configure a working provider and retry."],
            }

        # Reject absolute paths and traversal; only keep safe workspace-relative files.
        safe_files = {}
        for path, content in (result.get("files") or {}).items():
            normalized = str(path).replace("\\", "/").strip("/")
            parts = [part for part in normalized.split("/") if part]
            if (
                normalized
                and ".." not in parts
                and not normalized.startswith("/")
                and len(normalized) <= 300
            ):
                safe_files[normalized] = str(content)
        result["files"] = safe_files
        result["contributions"] = contributions

        conn.execute(
            "UPDATE agent_sessions SET status=?, result_json=? WHERE id=?",
            ("completed", json.dumps(result, ensure_ascii=False), session_id),
        )
        conn.commit()
        return {
            "session_id": session_id,
            "status": "completed",
            "result": result,
        }
    finally:
        conn.close()


@app.get("/api/agents")
def list_agents():
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        agents = db.list_agents(conn)
    finally:
        conn.close()
    return {"agents": agents}


@app.post("/api/agents")
def create_agent(req: AgentRequest):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        try:
            agent = db.upsert_agent(conn, **req.model_dump())
        except Exception as exc:
            raise HTTPException(409, str(exc)) from exc
    finally:
        conn.close()
    return agent


@app.put("/api/agents/{agent_id}")
def update_agent(agent_id: int, req: AgentRequest):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        existing = db.get_agent(conn, agent_id)
        if existing is None:
            raise HTTPException(404, "agent not found")
        try:
            agent = db.upsert_agent(conn, agent_id=agent_id, **req.model_dump())
        except Exception as exc:
            raise HTTPException(409, str(exc)) from exc
    finally:
        conn.close()
    return agent


@app.get("/api/agents/{agent_id}/performance")
def agent_performance(agent_id: int):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        agent = db.get_agent(conn, agent_id)
        if agent is None:
            raise HTTPException(404, "agent not found")
        row = conn.execute(
            "SELECT COUNT(*) AS appearances, "
            "ROUND(AVG(m.confidence), 3) AS average_confidence "
            "FROM messages m JOIN debate_rounds dr ON dr.id=m.round_id "
            "WHERE m.agent_id=?",
            (agent_id,),
        ).fetchone()
    finally:
        conn.close()
    return {
        "agent": agent,
        "appearances": int(row["appearances"]),
        "average_confidence": row["average_confidence"],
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
def list_debates(
    q: str | None = Query(None, max_length=200),
    backend: Literal["simulation", "ollama"] | None = None,
):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        debates = db.list_debates_summary(conn)
    finally:
        conn.close()
    if q:
        needle = q.lower()
        debates = [
            d for d in debates
            if needle in d["question"].lower()
            or needle in (d.get("recommendation") or "").lower()
        ]
    if backend:
        debates = [d for d in debates if d.get("backend") == backend]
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
    format: Literal["markdown", "json", "pdf"] = Query("markdown"),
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
    if format == "pdf":
        try:
            from io import BytesIO
            from reportlab.lib.pagesizes import letter
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

            buffer = BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=letter)
            styles = getSampleStyleSheet()
            story = [
                Paragraph("AI Council Decision Report", styles["Title"]),
                Spacer(1, 12),
                Paragraph(f"<b>Question:</b> {record['question']}", styles["BodyText"]),
                Paragraph(
                    f"<b>Recommendation:</b> {record['jury'].get('recommendation', 'Undecided')}",
                    styles["Heading2"],
                ),
            ]
            for item in record["jury"].get("reasoning", []):
                story.append(Paragraph(str(item), styles["BodyText"]))
                story.append(Spacer(1, 6))
            doc.build(story)
            pdf = buffer.getvalue()
        except ImportError as exc:
            raise HTTPException(503, "PDF export dependency is not installed") from exc
        return Response(
            content=pdf,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="ai-council-{debate_id}-{slug}.pdf"'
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


@app.get("/api/debates/status/{run_id}")
def debate_status(run_id: str):
    status = RUN_STATUS.get(run_id)
    if status is None:
        raise HTTPException(404, "run not found")
    return status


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
        run_id = req.run_id or uuid.uuid4().hex
        RUN_STATUS[run_id] = {
            "run_id": run_id,
            "status": "running",
            "message": "Starting independent analysis",
            "progress": 0,
            "log": ["Starting independent analysis"],
        }

        def progress(message: str) -> None:
            text = message.lower()
            progress_value = 10
            if "round" in text:
                progress_value = 35
            if "debate" in text or "challenge" in text:
                progress_value = 65
            if "final" in text:
                progress_value = 85
            if "jury" in text:
                progress_value = 95
            current = RUN_STATUS[run_id]
            log = list(current.get("log", []))
            if not log or log[-1] != message:
                log.append(message)
                log = log[-40:]
            RUN_STATUS[run_id] = {
                "run_id": run_id,
                "status": "running",
                "message": message,
                "progress": progress_value,
                "log": log,
            }

        try:
            selected = req.agents
            agent_specs: dict[str, dict] = {}
            if selected:
                for agent in db.list_agents(conn):
                    if agent["slug"] in selected:
                        agent_specs[agent["slug"]] = agent
                    if agent["slug"] == "jury":
                        agent_specs["jury"] = agent
            else:
                agent_specs = {
                    agent["slug"]: agent
                    for agent in db.list_agents(conn)
                    if agent["active"]
                }
                selected = [
                    slug for slug in agent_specs
                    if slug != "jury"
                ]
            RUN_STATUS[run_id]["participants"] = [
                agent_specs[slug].get("name", slug)
                for slug in selected
                if slug in agent_specs
            ]
            debate = run_council(
                req.question.strip(),
                clean_options,
                req.context.strip(),
                backend,
                rounds=req.rounds,
                progress_callback=progress,
                selected_agents=selected or None,
                agent_specs=agent_specs,
            )
        except Exception as exc:
            failed_log = list(RUN_STATUS[run_id].get("log", []))
            failed_log.append(f"Failed: {exc}")
            RUN_STATUS[run_id] = {
                "run_id": run_id,
                "status": "failed",
                "message": str(exc),
                "progress": 0,
                "log": failed_log[-40:],
            }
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
        RUN_STATUS[run_id] = {
            "run_id": run_id,
            "status": "completed",
            "message": "Jury report completed",
            "progress": 100,
            "debate_id": debate_id,
            "log": (RUN_STATUS.get(run_id, {}).get("log", []) + ["Jury report completed"])[-40:],
        }
        return {
            "debate_id": debate_id,
            "backend": "ollama",
            "simulated": False,
            "model": req.model,
            "run_id": run_id,
            "record": db.load_debate(conn, debate_id),
        }
    finally:
        conn.close()


@app.get("/api/agent-sessions")
def list_agent_sessions():
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        rows = conn.execute(
            "SELECT id, task, brief_json, status, result_json, created_at "
            "FROM agent_sessions ORDER BY id DESC"
        ).fetchall()
        sessions = []
        for row in rows:
            item = dict(row)
            item["brief"] = json.loads(item.pop("brief_json") or "{}")
            item["result"] = json.loads(item.pop("result_json") or "{}")
            sessions.append(item)
    finally:
        conn.close()
    return {"sessions": sessions}


@app.get("/api/agent-sessions/{session_id}")
def get_agent_session(session_id: int):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        row = conn.execute(
            "SELECT id, task, brief_json, status, result_json, created_at "
            "FROM agent_sessions WHERE id=?",
            (session_id,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(404, "agent session not found")
    item = dict(row)
    item["brief"] = json.loads(item.pop("brief_json") or "{}")
    item["result"] = json.loads(item.pop("result_json") or "{}")
    return item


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
