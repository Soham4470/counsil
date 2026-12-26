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
    POST   /api/debates               run a live debate with connected AI providers
    GET    /api/lab                   Evaluation Lab results (simulated)
    POST   /api/lab/run               re-run the Lab simulation with seed & shared_bias_rho
"""

from __future__ import annotations

import base64
import json
import hashlib
import hmac
import os
import re
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

from council import db
from council.demo import AGENTS
from council.eval_lab import SHARED_BIAS_RHO, run_lab
from council.llm import DEFAULT_OLLAMA_MODEL, DEFAULT_OLLAMA_URL, check_ollama_status
from council.providers import ModelBackend, create_backend, provider_status

DATA = ROOT / "data"
DB_PATH = DATA / "council.sqlite"
DASHBOARD = ROOT / "dashboard.html"
RUN_STATUS: dict[str, dict] = {}
_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_SESSION_COOKIE = "ai_council_session"
_SESSION_TTL_SECONDS = 12 * 60 * 60
_LOGIN_ATTEMPTS: dict[str, tuple[float, int]] = {}
_LOGIN_ATTEMPTS_LOCK = threading.Lock()


def _ensure_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = db.connect(DB_PATH)
    try:
        db.init_db(conn)
        db.ensure_default_agents(conn, AGENTS)
        db.remove_seeded_demo_debates(conn)
    finally:
        conn.close()


def _access_control_enabled() -> bool:
    return bool(os.environ.get("APP_ACCESS_PASSWORD"))


def _session_token() -> str | None:
    secret = os.environ.get("APP_SESSION_SECRET")
    if not secret:
        return None
    expires = str(int(time.time()) + _SESSION_TTL_SECONDS)
    payload = base64.urlsafe_b64encode(expires.encode("ascii")).decode("ascii").rstrip("=")
    signature = hmac.new(secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def _valid_session(token: str | None) -> bool:
    secret = os.environ.get("APP_SESSION_SECRET")
    if not token or not secret:
        return False
    try:
        payload, signature = token.split(".", 1)
        expected = hmac.new(
            secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return False
        expires = int(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (ValueError, UnicodeDecodeError):
        return False
    return expires > int(time.time())


def _daily_model_call_limit() -> int:
    try:
        limit = int(os.environ.get("APP_DAILY_MODEL_CALL_LIMIT", "50"))
    except ValueError as exc:
        raise RuntimeError("APP_DAILY_MODEL_CALL_LIMIT must be a positive integer.") from exc
    if limit < 1:
        raise RuntimeError("APP_DAILY_MODEL_CALL_LIMIT must be a positive integer.")
    return limit


def _reserve_model_call() -> None:
    if not _access_control_enabled():
        return
    limit = _daily_model_call_limit()
    usage_day = datetime.now(timezone.utc).date().isoformat()
    conn = db.connect(DB_PATH)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT calls FROM model_usage WHERE usage_day=?",
            (usage_day,),
        ).fetchone()
        calls = int(row["calls"]) if row else 0
        if calls >= limit:
            conn.rollback()
            raise HTTPException(
                429,
                f"Daily AI model-call limit reached ({limit}). Try again after UTC midnight.",
            )
        conn.execute(
            "INSERT INTO model_usage (usage_day, calls) VALUES (?, 1) "
            "ON CONFLICT(usage_day) DO UPDATE SET calls=excluded.calls",
            (usage_day,),
        ) if row is None else conn.execute(
            "UPDATE model_usage SET calls=? WHERE usage_day=?",
            (calls + 1, usage_day),
        )
        conn.commit()
    finally:
        conn.close()


class _BudgetedBackend(ModelBackend):
    def __init__(self, backend: ModelBackend):
        self._backend = backend

    @property
    def model(self) -> str:
        return self._backend.model

    @model.setter
    def model(self, value: str) -> None:
        self._backend.model = value

    @property
    def provider(self) -> str:
        return self._backend.provider

    def generate(self, system: str, user: str, json_mode: bool = True) -> str:
        _reserve_model_call()
        return self._backend.generate(system, user, json_mode=json_mode)


def _create_budgeted_backend(
    provider: str,
    model: str | None = None,
    *,
    ollama_url: str | None = None,
    ollama_model: str | None = None,
) -> _BudgetedBackend:
    return _BudgetedBackend(
        create_backend(
            provider,
            model,
            ollama_url=ollama_url,
            ollama_model=ollama_model,
        )
    )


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


def _configured_provider_names(ollama_url: str = DEFAULT_OLLAMA_URL) -> list[str]:
    names = [
        name for name, status in provider_status().items()
        if status["configured"]
    ]
    if check_ollama_status(ollama_url, timeout=0.6)["available"]:
        names.insert(0, "ollama")
    return names


def _assign_providers(
    specs: dict[str, dict],
    slugs: list[str],
    provider: str,
    *,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    ollama_model: str | None = None,
) -> tuple[dict[str, dict], list[str]]:
    configured = provider_status()
    available = _configured_provider_names(ollama_url) if provider == "auto" else [provider]
    if not available:
        raise HTTPException(
            503,
            "No AI provider is ready. Add API keys to .env or start Ollama, then retry.",
        )
    if provider != "auto" and provider != "ollama" and not configured.get(provider, {}).get("configured"):
        env_name = configured.get(provider, {}).get("environment_variable", "provider API key")
        raise HTTPException(503, f"{provider} is not configured. Add {env_name} to .env.")
    if provider == "ollama" and not check_ollama_status(ollama_url, timeout=0.6)["available"]:
        raise HTTPException(503, "Ollama is not running. Start it or choose Auto.")

    resolved: dict[str, dict] = {}
    used: list[str] = []
    for index, slug in enumerate(slugs):
        spec = dict(specs.get(slug, {}))
        saved_provider = str(spec.get("provider") or "ollama").lower()
        saved_model = spec.get("model")
        if provider == "auto" and (saved_provider != "ollama" or saved_model):
            selected_provider = saved_provider
        elif provider == "auto":
            selected_provider = available[index % len(available)]
        else:
            selected_provider = provider
        spec["provider"] = selected_provider
        spec["model"] = (
            saved_model if selected_provider == saved_provider else None
        )
        if selected_provider == "ollama" and not spec["model"]:
            spec["model"] = ollama_model or DEFAULT_OLLAMA_MODEL
        resolved[slug] = spec
        if selected_provider not in used:
            used.append(selected_provider)

    jury = dict(specs.get("jury", {}))
    saved_jury_provider = str(jury.get("provider") or "ollama").lower()
    if provider == "auto" and (
        saved_jury_provider != "ollama" or jury.get("model")
    ):
        jury_provider = saved_jury_provider
    else:
        jury_provider = available[len(slugs) % len(available)]
    jury["provider"] = jury_provider
    if jury_provider != saved_jury_provider:
        jury["model"] = None
    if jury_provider == "ollama" and not jury.get("model"):
        jury["model"] = ollama_model or DEFAULT_OLLAMA_MODEL
    resolved["jury"] = jury
    if jury_provider not in used:
        used.append(jury_provider)
    return resolved, used


def _parse_model_json(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    payload = text[start:end + 1] if start >= 0 and end > start else text
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError("AI response must be a JSON object.")
    return data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.environ.get("APP_ENV", "").lower() == "production":
        access_password = os.environ.get("APP_ACCESS_PASSWORD", "")
        session_secret = os.environ.get("APP_SESSION_SECRET", "")
        if len(access_password) < 16:
            raise RuntimeError("Production requires APP_ACCESS_PASSWORD with at least 16 characters.")
        if len(session_secret) < 32:
            raise RuntimeError("Production requires APP_SESSION_SECRET with at least 32 characters.")
        _daily_model_call_limit()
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


@app.middleware("http")
async def require_shared_access(request: Request, call_next):
    public_paths = {"/", "/api/health", "/api/auth/status", "/api/auth/login"}
    if (
        not _access_control_enabled()
        or request.url.path in public_paths
        or request.method == "OPTIONS"
        or _valid_session(request.cookies.get(_SESSION_COOKIE))
    ):
        return await call_next(request)
    return JSONResponse(
        status_code=401,
        content={"detail": "Sign in with the AI Council access password to continue."},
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
    backend: Literal["ollama", "auto"] = "auto"
    provider: Literal["auto", "ollama", "openai", "gemini", "anthropic", "xai"] = "auto"
    model: str = DEFAULT_OLLAMA_MODEL
    ollama_url: str = DEFAULT_OLLAMA_URL
    agents: list[str] = Field(default_factory=list, max_length=6)
    run_id: str | None = None


class AgentRequest(BaseModel):
    slug: str = Field(..., min_length=2, max_length=80)
    name: str = Field(..., min_length=2, max_length=120)
    role_prompt: str = Field(..., min_length=10, max_length=4000)
    provider: Literal["ollama", "openai", "gemini", "anthropic", "xai"] = "ollama"
    model: str | None = Field(None, max_length=200)
    active: bool = True


class AgentSessionRequest(BaseModel):
    task: str = Field(..., min_length=5, max_length=10000)
    brief: str = Field("", max_length=20000)
    stack: str = Field("html_css_javascript", max_length=200)
    agents: list[str] = Field(default_factory=list, max_length=12)
    provider: Literal["auto", "ollama", "openai", "gemini", "anthropic", "xai"] = "auto"


class AgentMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=10000)


class LabRequest(BaseModel):
    seed: int = Field(20261224, ge=0, le=2_147_483_647)
    shared_bias_rho: float = Field(SHARED_BIAS_RHO, ge=0.0, le=0.8)
    persist: bool = False


class LoginRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=500)


@app.get("/api/auth/status")
def auth_status(request: Request):
    required = _access_control_enabled()
    return {
        "required": required,
        "authenticated": not required or _valid_session(request.cookies.get(_SESSION_COOKIE)),
    }


@app.post("/api/auth/login")
def auth_login(req: LoginRequest, request: Request, response: Response):
    expected = os.environ.get("APP_ACCESS_PASSWORD")
    if not expected:
        return {"authenticated": True}

    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _LOGIN_ATTEMPTS_LOCK:
        start, failures = _LOGIN_ATTEMPTS.get(client_ip, (now, 0))
        if now - start >= 60:
            start, failures = now, 0
        if failures >= 10:
            raise HTTPException(429, "Too many sign-in attempts. Wait one minute and try again.")

    if not hmac.compare_digest(req.password, expected):
        with _LOGIN_ATTEMPTS_LOCK:
            _LOGIN_ATTEMPTS[client_ip] = (start, failures + 1)
        raise HTTPException(401, "Incorrect access password.")

    with _LOGIN_ATTEMPTS_LOCK:
        _LOGIN_ATTEMPTS.pop(client_ip, None)
    token = _session_token()
    if token is None:
        raise HTTPException(503, "The server session secret is not configured.")
    response.set_cookie(
        _SESSION_COOKIE,
        token,
        max_age=_SESSION_TTL_SECONDS,
        httponly=True,
        secure=os.environ.get("APP_ENV", "").lower() == "production",
        samesite="strict",
        path="/",
    )
    return {"authenticated": True}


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
    providers = provider_status()
    return {
        "status": "ok",
        "version": app.version,
        "backend_default": "auto",
        "simulation_only": False,
        "ollama_url": ollama["url"],
        "ollama_available": ollama["available"],
        "ollama_models": ollama["models"],
        "ollama_default_model": DEFAULT_OLLAMA_MODEL,
        "providers": providers,
        "db_counts": counts,
    }


@app.get("/api/providers")
def list_providers():
    return {"providers": provider_status()}


def _run_agent_builder_turn(
    task: str,
    brief: str,
    stack: str,
    current_request: str,
    agent_specs: dict[str, dict],
    provider_names: list[str],
    *,
    previous_result: dict | None = None,
    messages: list[dict] | None = None,
) -> dict:
    previous = previous_result or {}
    history = messages or []
    previous_files = previous.get("files") or {}
    history_text = json.dumps(history[-20:], ensure_ascii=False)
    files_text = json.dumps(previous_files, ensure_ascii=False)
    contributions: dict[str, dict] = {}
    provider_assignments = {
        slug: {
            "provider": spec.get("provider", "ollama"),
            "model": spec.get("model"),
        }
        for slug, spec in agent_specs.items()
    }

    for slug, agent in agent_specs.items():
        if slug == "jury":
            continue
        system = (
            f"You are {agent['name']}, a software engineering agent. {agent['role_prompt']} "
            "Work as a collaborative coding assistant. Propose concrete changes that fulfill the "
            "user's latest request while preserving unrelated existing behavior. Return JSON with "
            '"plan" (list), "files" (object mapping safe relative paths to complete file contents), '
            '"risks" (list), "assumptions" (list), and "tests" (list). Do not return shell commands.'
        )
        user = (
            f"Original task: {task}\nBrief: {brief or 'None'}\nPreferred stack: {stack}\n"
            f"Conversation so far: {history_text}\nCurrent project files: {files_text}\n"
            f"Latest user request: {current_request}\n"
            "Only include files that should be created or changed. Return full contents for each."
        )
        try:
            backend = _create_budgeted_backend(
                str(agent.get("provider") or "ollama"),
                agent.get("model"),
            )
            contributions[slug] = _parse_model_json(backend.generate(system, user))
        except (ConnectionError, RuntimeError, ValueError, TimeoutError, KeyError, TypeError) as exc:
            contributions[slug] = {
                "error": str(exc),
                "plan": [],
                "files": {},
                "risks": [f"Agent unavailable: {exc}"],
                "assumptions": [],
                "tests": [],
            }

    jury = agent_specs.get("jury")
    if not jury:
        raise HTTPException(503, "The Jury agent is missing. Add or activate the Jury agent, then retry.")
    jury_system = (
        "You are the Jury / Chief Software Architect. Combine the selected agents' proposals into "
        "a complete implementation. Continue from the existing files and conversation, honor the "
        "latest user request, preserve unrelated behavior, resolve conflicts, and include only safe "
        "relative paths. Return complete file contents for files that should be created or changed. "
        'Return JSON with "summary", "plan" (list), "files" (object), "risks" (list), '
        '"assumptions" (list), "tests" (list), and "next_steps" (list). Do not return shell commands.'
    )
    jury_user = (
        f"Original task: {task}\nBrief: {brief or 'None'}\nPreferred stack: {stack}\n"
        f"Conversation so far: {history_text}\nExisting files: {files_text}\n"
        f"Latest user request: {current_request}\n"
        f"Agent proposals: {json.dumps(contributions, ensure_ascii=False)}"
    )
    try:
        jury_backend = _create_budgeted_backend(
            str(jury.get("provider") or "ollama"),
            jury.get("model"),
        )
        result = _parse_model_json(jury_backend.generate(jury_system, jury_user))
    except (ConnectionError, RuntimeError, ValueError, TimeoutError, KeyError, TypeError) as exc:
        raise HTTPException(503, f"The Jury could not finish this build: {exc}") from exc

    raw_files = result.get("files") or {}
    if not isinstance(raw_files, dict):
        raise HTTPException(502, "The Jury response did not contain a valid files object.")
    safe_files = {}
    for path, content in raw_files.items():
        normalized = str(path).replace("\\", "/")
        parts = normalized.split("/")
        if (
            normalized
            and not normalized.startswith("/")
            and not re.match(r"^[a-zA-Z]:", normalized)
            and ".." not in parts
            and len(normalized) <= 300
        ):
            safe_files[normalized] = str(content)
    result["files"] = safe_files
    result["contributions"] = contributions
    result["providers_used"] = provider_names
    result["provider_assignments"] = provider_assignments
    result["saved_copies"] = previous.get("saved_copies", [])
    result["messages"] = [
        *history[-38:],
        {"role": "user", "text": current_request},
        {"role": "assistant", "text": str(result.get("summary") or "Your AI team updated the project.")},
    ]
    return result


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
                json.dumps({
                    "brief": req.brief.strip(),
                    "stack": req.stack.strip(),
                    "agents": req.agents,
                    "provider": req.provider,
                }),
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

        try:
            participant_slugs = [agent["slug"] for agent in participants]
            all_specs = {agent["slug"]: agent for agent in agent_rows}
            resolved_specs, providers_used = _assign_providers(
                all_specs,
                participant_slugs,
                req.provider,
            )
            session_metadata = json.loads(
                conn.execute(
                    "SELECT brief_json FROM agent_sessions WHERE id=?",
                    (session_id,),
                ).fetchone()["brief_json"]
            )
            session_metadata["agent_specs"] = resolved_specs
            session_metadata["providers_used"] = providers_used
            conn.execute(
                "UPDATE agent_sessions SET brief_json=? WHERE id=?",
                (json.dumps(session_metadata, ensure_ascii=False), session_id),
            )
            result = _run_agent_builder_turn(
                req.task.strip(),
                req.brief.strip(),
                req.stack.strip(),
                req.task.strip(),
                resolved_specs,
                providers_used,
            )
        except HTTPException as exc:
            conn.execute(
                "UPDATE agent_sessions SET status=?, result_json=? WHERE id=?",
                ("failed", json.dumps({"error": exc.detail}), session_id),
            )
            conn.commit()
            raise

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
    backend: Literal["simulation", "ollama", "multi-provider", "openai", "gemini", "anthropic", "xai"] | None = None,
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
        from council.orchestrator import run_council

        clean_options = [o.strip() for o in req.options if o.strip()]
        if len(clean_options) < 2:
            raise HTTPException(422, "Provide at least two non-empty options.")

        backend = _create_budgeted_backend(
            "ollama",
            req.model,
            ollama_url=req.ollama_url,
        )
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
            agent_specs, providers_used = _assign_providers(
                agent_specs,
                selected,
                req.provider,
                ollama_url=req.ollama_url,
                ollama_model=req.model,
            )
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
                backend_factory=_create_budgeted_backend,
            )
        except HTTPException as exc:
            failed_log = list(RUN_STATUS[run_id].get("log", []))
            failed_log.append(f"Failed: {exc.detail}")
            RUN_STATUS[run_id] = {
                "run_id": run_id,
                "status": "failed",
                "message": str(exc.detail),
                "progress": 0,
                "log": failed_log[-40:],
            }
            raise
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
            raise HTTPException(503, f"AI provider failed: {exc}") from exc

        provider_label = ", ".join(providers_used)
        backend_label = "multi-provider" if req.provider == "auto" else req.provider
        debate_id = db.persist_demo_debate(
            conn,
            debate,
            AGENTS,
            backend=backend_label,
            simulated=False,
            model=provider_label,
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
            "backend": backend_label,
            "simulated": False,
            "model": provider_label,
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


@app.post("/api/agent-sessions/{session_id}/messages")
def continue_agent_session(session_id: int, req: AgentMessageRequest):
    message = req.message.strip()
    if not message:
        raise HTTPException(422, "Enter a message before sending.")
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        row = conn.execute(
            "SELECT task, brief_json, result_json, status FROM agent_sessions WHERE id=?",
            (session_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "app-building session not found")
        if row["status"] != "completed":
            raise HTTPException(409, "This session is not ready for another message.")
        metadata = json.loads(row["brief_json"] or "{}")
        previous = json.loads(row["result_json"] or "{}")
        selected = metadata.get("agents") or list(previous.get("contributions", {}))
        agent_rows = db.list_agents(conn)
        stored_specs = metadata.get("agent_specs") or {}
        current_specs = {agent["slug"]: agent for agent in agent_rows}
        current_specs.update(stored_specs)
        resolved_specs, providers_used = _assign_providers(
            current_specs,
            selected,
            metadata.get("provider", "auto"),
        )
        result = _run_agent_builder_turn(
            row["task"],
            metadata.get("brief", ""),
            metadata.get("stack", "html_css_javascript"),
            message,
            resolved_specs,
            providers_used,
            previous_result=previous,
            messages=previous.get("messages", []),
        )
        metadata["agent_specs"] = resolved_specs
        metadata["providers_used"] = providers_used
        conn.execute(
            "UPDATE agent_sessions SET brief_json=?, result_json=? WHERE id=?",
            (
                json.dumps(metadata, ensure_ascii=False),
                json.dumps(result, ensure_ascii=False),
                session_id,
            ),
        )
        conn.commit()
        return {
            "session_id": session_id,
            "status": "completed",
            "result": result,
        }
    finally:
        conn.close()


@app.post("/api/agent-sessions/{session_id}/save")
def save_agent_session_files(session_id: int):
    _ensure_db()
    conn = db.connect(DB_PATH)
    try:
        row = conn.execute(
            "SELECT result_json FROM agent_sessions WHERE id=? AND status='completed'",
            (session_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "completed app-building session not found")
        result = json.loads(row["result_json"] or "{}")
        if not isinstance(result, dict):
            raise HTTPException(422, "This build has invalid saved results.")
        files = result.get("files") or {}
        if not files:
            raise HTTPException(422, "This build has no files to save.")
        if not isinstance(files, dict):
            raise HTTPException(422, "This build has an invalid files list.")
        if len(files) > 100:
            raise HTTPException(422, "This build has too many files to save at once.")
        total_bytes = sum(len(str(content).encode("utf-8")) for content in files.values())
        if total_bytes > 20_000_000:
            raise HTTPException(422, "This build is larger than the 20 MB save limit.")

        saved_copies = result.get("saved_copies") or []
        if not isinstance(saved_copies, list):
            raise HTTPException(422, "This build has an invalid saved-copy history.")
        version = len(saved_copies) + 1
        workspace_root = (ROOT / "generated_apps").resolve()
        revision_root = workspace_root / f"session-{session_id}" / f"version-{version}"
        try:
            revision_root.resolve().relative_to(ROOT.resolve())
        except ValueError as exc:
            raise HTTPException(400, "Generated project path is not inside the app workspace.") from exc
        if revision_root.exists():
            raise HTTPException(409, "That project version already exists. Refresh the session and try again.")

        safe_files = []
        seen_paths = set()
        for raw_path, content in files.items():
            normalized = str(raw_path).replace("\\", "/")
            parts = normalized.split("/")
            if (
                not normalized
                or len(normalized) > 300
                or normalized.startswith("/")
                or re.match(r"^[a-zA-Z]:", normalized)
                or any(part in {"", ".", ".."} for part in parts)
                or any(re.search(r'[<>:"|?*]', part) or part.endswith((" ", ".")) for part in parts)
                or any(part.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES for part in parts)
                or normalized in seen_paths
            ):
                raise HTTPException(422, f"Unsafe generated file path: {normalized}")
            seen_paths.add(normalized)
            safe_files.append((parts, str(content)))

        try:
            revision_root.mkdir(parents=True)
        except FileExistsError as exc:
            raise HTTPException(409, "That project version already exists. Refresh the session and try again.") from exc
        for parts, content in safe_files:
            destination = revision_root.joinpath(*parts)
            try:
                destination.resolve().relative_to(revision_root.resolve())
            except ValueError as exc:
                raise HTTPException(422, "Generated file path escapes its project folder.") from exc
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content, encoding="utf-8")

        relative_path = revision_root.relative_to(ROOT).as_posix()
        saved_copies.append({"path": relative_path, "file_count": len(files)})
        result["saved_copies"] = saved_copies
        conn.execute(
            "UPDATE agent_sessions SET result_json=? WHERE id=?",
            (json.dumps(result, ensure_ascii=False), session_id),
        )
        conn.commit()
        return {"saved": True, "path": relative_path, "file_count": len(files)}
    except OSError as exc:
        raise HTTPException(500, f"Could not save the generated project: {exc}") from exc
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
