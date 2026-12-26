"""Tests for the AI Council decision core, persistence, orchestrator, and API."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from council import db  # noqa: E402
from council.charts import opinion_series  # noqa: E402
from council.demo import AGENTS, DEMO  # noqa: E402
from council.eval_lab import mcnemar_exact, run_lab, wilson_ci  # noqa: E402
from council.orchestrator import JuryModel, TurnModel, _extract_json, build_graph, run_council  # noqa: E402
from council.providers import provider_status  # noqa: E402


# ---------- database ----------

def test_schema_persist_and_load(tmp_path):
    conn = db.connect(tmp_path / "t.sqlite")
    db.init_db(conn)
    counts = db.table_counts(conn)
    assert set(counts) == {
        "users", "agents", "debates", "debate_participants", "debate_rounds",
        "messages", "arguments", "evidence", "evaluations", "final_reports",
        "agent_sessions",
    }
    debate_id = db.persist_demo_debate(conn, DEMO, AGENTS)
    counts = db.table_counts(conn)
    assert counts["debates"] == 1
    assert counts["users"] == 1
    assert counts["agents"] == 7
    assert counts["debate_rounds"] == 3
    assert counts["messages"] == 21
    assert counts["arguments"] == counts["evidence"] == 19
    assert counts["final_reports"] == 1

    loaded = db.load_debate(conn, debate_id)
    assert loaded["question"] == DEMO["question"]
    assert loaded["context"] == DEMO["context"]
    assert loaded["options"] == DEMO["options"]
    assert loaded["simulated"] is True
    assert len(loaded["rounds"]) == 3
    assert loaded["rounds"][0]["label"] == "Independent analysis"
    assert sum(len(r["turns"]) for r in loaded["rounds"]) == 21
    assert any(t.get("replies_to") == "devils_advocate" for t in loaded["rounds"][1]["turns"])
    assert loaded["jury"]["recommendation"] == "Use an existing platform"
    assert loaded["graph"] and len(loaded["graph"]["nodes"]) > 0
    first_claim = next(t for t in loaded["rounds"][0]["turns"] if t["agent"] == "technology_architect")["claims"][0]
    assert first_claim["evidence"] == "assumption"
    assert db.load_debate(conn, 999) is None

    # Persisting a second debate reuses demo_user instead of duplicating users
    second_id = db.persist_demo_debate(conn, DEMO, AGENTS)
    assert db.table_counts(conn)["users"] == 1
    assert db.table_counts(conn)["debates"] == 2

    # Deleting cascades cleanly
    assert db.delete_debate(conn, second_id) is True
    assert db.delete_debate(conn, second_id) is False
    assert db.table_counts(conn)["debates"] == 1
    assert db.table_counts(conn)["messages"] == 21
    conn.close()


def test_persist_evaluations_and_markdown_export(tmp_path):
    lab = run_lab(seed=20261224)
    conn = db.connect(tmp_path / "eval.sqlite")
    db.init_db(conn)
    debate_id = db.persist_demo_debate(conn, DEMO, AGENTS)
    n_eval = db.persist_lab_evaluations(conn, lab, replace_existing=True)
    assert n_eval == 30 * 6
    assert db.table_counts(conn)["evaluations"] == 180

    rec = db.load_debate(conn, debate_id)
    md = db.export_debate_markdown(rec)
    assert "# AI Council Decision Report" in md
    assert DEMO["question"] in md
    assert "Use an existing platform" in md
    conn.close()


# ---------- statistics ----------

def test_wilson_interval_properties():
    lo, hi = wilson_ci(50, 100)
    assert 0.39 < lo < 0.41 and 0.59 < hi < 0.61
    lo, hi = wilson_ci(0, 100)
    assert lo == 0.0 and 0.0 < hi < 0.05
    lo, hi = wilson_ci(100, 100)
    assert hi == pytest.approx(1.0) and 0.95 < lo < 1.0


def test_mcnemar():
    import numpy as np
    x = np.array([1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0])
    y = np.array([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 0])
    n_x, n_y, p = mcnemar_exact(x, y)
    assert (n_x, n_y) == (12, 2)
    assert p < 0.05
    n_x, n_y, p = mcnemar_exact(x, x)
    assert (n_x, n_y, p) == (0, 0, 1.0)


# ---------- Evaluation Lab simulation ----------

@pytest.fixture(scope="module")
def lab():
    return run_lab(seed=20261224)


def test_lab_structure_and_invariants(lab):
    assert lab["meta"]["simulated"] is True
    assert len(lab["summary"]) == 6
    assert len(lab["item_summary"]) == 180
    names = [s["name"] for s in lab["summary"]]
    assert names == [
        "single", "panel", "council", "council_1round",
        "council_no_devil", "council_no_evidence",
    ]
    for s in lab["summary"]:
        assert 0.0 <= s["accuracy_lo"] <= s["accuracy"] <= s["accuracy_hi"] <= 1.0
        assert 0.0 <= s["evidence_q"] <= 1.0
        assert 0.0 <= s["coverage"] <= 1.0
        assert s["tokens"] > 0 and s["seconds"] > 0
    by = {s["name"]: s for s in lab["summary"]}
    assert by["council"]["accuracy"] > by["single"]["accuracy"] + 0.05
    assert by["council"]["accuracy"] > by["panel"]["accuracy"] + 0.05
    assert by["council_no_evidence"]["accuracy"] < by["council"]["accuracy"] - 0.05
    assert by["council_no_devil"]["contradiction_q"] < by["council"]["contradiction_q"] - 0.2
    assert by["council"]["tokens"] > 20 * by["single"]["tokens"]
    assert len(lab["tests"]) == 5
    t = {x["vs"]: x for x in lab["tests"]}
    assert t["single"]["p_value"] < 0.001
    assert t["council_no_devil"]["p_value"] > 0.05


def test_lab_is_deterministic(lab):
    again = run_lab(seed=20261224)
    assert again["summary"] == lab["summary"]


def test_opinion_series_custom_options():
    custom = {
        "options": ["Hire locally", "Hire remote"],
        "jury": {"recommendation": "Hire remote"},
        "rounds": [
            {"round_no": 0, "phase": "opening", "turns": [
                {"agent": "financial_analyst", "position": "Hire remote", "confidence": 0.8},
                {"agent": "user_advocate", "position": "Hire locally", "confidence": 0.7},
            ]},
        ],
    }
    op = opinion_series(custom)
    assert op["primary"] == "Hire remote"
    assert op["series"]["financial_analyst"] == [0.8]
    assert op["series"]["user_advocate"] == pytest.approx([0.3])
    assert op["support"] == [(1, 1, 0)]


# ---------- orchestrator helpers & mocked live run ----------

def test_extract_json_handles_fences_and_prose():
    raw = '```json\n{"position": "A", "confidence": 0.7, "statement": "ok"}\n```'
    assert _extract_json(raw)["position"] == "A"
    raw = 'Here is my answer: {"position": "B", "confidence": 0.4, "statement": "x"} thanks'
    assert _extract_json(raw)["position"] == "B"
    with pytest.raises(ValueError):
        _extract_json("no json here")


def test_provider_status_has_requested_backends():
    status = provider_status()
    assert set(status) == {"openai", "gemini", "anthropic", "xai"}


def test_turn_model_coerces_and_clamps():
    t = TurnModel(position="A", confidence="1.7", statement="hello")
    assert t.confidence == 1.0
    t = TurnModel(position="A", confidence="high", statement="hello")
    assert t.confidence == 0.5


def test_jury_model_coerces_strings_and_scores():
    j = JuryModel(
        recommendation="Alpha",
        reasoning="Single reason",
        scores={"Alpha": "1.5", "Beta": "0.3", "Bad": "oops"},
    )
    assert j.reasoning == ["Single reason"]
    assert j.scores == {"Alpha": 1.0, "Beta": 0.3}


def test_build_graph_from_turns():
    graph = build_graph(DEMO["rounds"])
    kinds = {n["kind"] for n in graph["nodes"]}
    assert kinds == {"agent", "claim"}
    assert len([n for n in graph["nodes"] if n["kind"] == "agent"]) == 6
    assert len(graph["edges"]) == sum(
        len(t.get("claims", []))
        for r in DEMO["rounds"]
        if r["phase"] != "final"
        for t in r["turns"]
    )
    assert any(e["kind"] == "attacks" for e in graph["edges"])


def test_run_council_with_mock_backend(tmp_path):
    class MockBackend:
        def __init__(self):
            self.calls = 0

        def generate(self, system: str, user: str) -> str:
            self.calls += 1
            if "Jury / Chairperson" in system:
                return json.dumps({
                    "recommendation": "Use Postgres",
                    "headline": "Use Postgres for reliability.",
                    "scores": {"Use Postgres": 0.84, "Use SQLite": 0.52},
                    "reasoning": ["Scales better for concurrent writes."],
                    "advantages": ["Strong concurrency"],
                    "disadvantages": ["Ops overhead"],
                    "risks": ["Backup setup"],
                    "open_questions": ["Expected write throughput?"],
                    "dissent": "SQLite is simpler for single-node apps.",
                })
            # Return invalid JSON once to exercise retry logic
            if self.calls == 1:
                return "Oops not json"
            return json.dumps({
                "position": "Use Postgres",
                "confidence": 0.72,
                "statement": "Postgres handles concurrent writers cleanly.",
                "claims": [{
                    "topic": "concurrency",
                    "text": "Postgres supports concurrent multi-writer workloads.",
                    "stance": "supports",
                    "evidence": "assumption",
                }],
            })

    mock = MockBackend()
    live_updates = []
    debate = run_council(
        "Postgres or SQLite?",
        ["Use Postgres", "Use SQLite"],
        "Web SaaS",
        mock,
        rounds=1,
        progress_callback=live_updates.append,
    )
    assert len(debate["rounds"]) == 3
    assert debate["jury"]["recommendation"] == "Use Postgres"
    assert len(debate["graph"]["nodes"]) >= 7
    assert mock.calls == (6 * 3 + 1) + 1  # opening + 1 debate + final + jury + 1 retry
    assert any("opening:" in update for update in live_updates)
    assert any("final:" in update for update in live_updates)

    conn = db.connect(tmp_path / "live.sqlite")
    db.init_db(conn)
    did = db.persist_demo_debate(conn, debate, AGENTS, backend="ollama", simulated=False, model="mock:7b")
    rec = db.load_debate(conn, did)
    assert rec["simulated"] is False
    assert rec["model"] == "mock:7b"
    assert rec["options"] == ["Use Postgres", "Use SQLite"]
    conn.close()


# ---------- API ----------

@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import app as app_module

    monkeypatch.setattr(app_module, "DB_PATH", tmp_path / "api.sqlite")
    with TestClient(app_module.app) as c:
        yield c


def test_api_health_and_index(client):
    r = client.get("/api/health?probe_ollama=false")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and "db_counts" in body and "ollama_available" in body
    assert body["db_counts"]["debates"] == 0
    if (ROOT / "dashboard.html").exists():
        r = client.get("/")
        assert r.status_code == 200 and "AI Council" in r.text
        assert 'data-mode="council"' in r.text
        assert 'data-mode="builder"' in r.text
        assert 'data-tab="builder"' not in r.text
        assert "Advice from each agent" in r.text
        assert "Example debate" not in r.text
        assert "No debates yet" in r.text
        assert "OpenAI API keys" in r.text
        assert "Google AI Studio API keys" in r.text
        assert "Anthropic API keys" in r.text
        assert "xAI API keys" in r.text
        assert "auth-form" in r.text


def test_shared_access_login_and_daily_model_call_limit(client, monkeypatch):
    import app as app_module
    from fastapi import HTTPException

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_ACCESS_PASSWORD", "a-long-shared-access-password")
    monkeypatch.setenv("APP_SESSION_SECRET", "s" * 40)
    monkeypatch.setenv("APP_DAILY_MODEL_CALL_LIMIT", "1")

    assert client.get("/api/auth/status").json() == {
        "required": True,
        "authenticated": False,
    }
    assert client.get("/api/agents").status_code == 401
    assert client.post("/api/auth/login", json={"password": "wrong"}).status_code == 401

    login = client.post(
        "/api/auth/login",
        json={"password": "a-long-shared-access-password"},
    )
    assert login.status_code == 200
    assert "HttpOnly" in login.headers["set-cookie"]
    assert "Secure" in login.headers["set-cookie"]
    assert client.get("https://testserver/api/agents").status_code == 200

    class MockBackend:
        provider = "ollama"
        model = "test-model"

        def generate(self, _system, _user, json_mode=True):
            return "{}"

    backend = app_module._BudgetedBackend(MockBackend())
    assert backend.generate("system", "user") == "{}"
    with pytest.raises(HTTPException) as err:
        backend.generate("system", "user")
    assert err.value.status_code == 429


def test_api_debate_lifecycle(client, monkeypatch):
    monkeypatch.setattr("app.check_ollama_status", lambda *args, **kwargs: {"available": True})
    monkeypatch.setattr("council.orchestrator.run_council", lambda *args, **kwargs: DEMO)
    r = client.post("/api/debates", json={
        "question": DEMO["question"],
        "backend": "auto",
        "provider": "ollama",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["simulated"] is False
    debate_id = body["debate_id"]
    assert body["record"]["jury"]["recommendation"] == "Use an existing platform"

    listing = client.get("/api/debates").json()["debates"]
    assert any(d["id"] == debate_id for d in listing)

    one = client.get(f"/api/debates/{debate_id}")
    assert one.status_code == 200 and len(one.json()["rounds"]) == 3
    assert client.get("/api/debates/99999").status_code == 404

    md = client.get(f"/api/debates/{debate_id}/export?format=markdown")
    assert md.status_code == 200 and "# AI Council Decision Report" in md.text
    js = client.get(f"/api/debates/{debate_id}/export?format=json")
    assert js.status_code == 200 and js.json()["id"] == debate_id
    pdf = client.get(f"/api/debates/{debate_id}/export?format=pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"].startswith("application/pdf")

    summary = client.get("/api/db/summary")
    assert summary.status_code == 200 and summary.json()["counts"]["debates"] >= 1

    deleted = client.delete(f"/api/debates/{debate_id}")
    assert deleted.status_code == 200 and deleted.json()["deleted"] is True
    assert client.delete(f"/api/debates/{debate_id}").status_code == 404


def test_api_removes_seeded_debate_but_keeps_user_debates(client):
    import app as app_module

    conn = db.connect(app_module.DB_PATH)
    seeded_id = db.persist_demo_debate(conn, DEMO, AGENTS)
    user_debate_id = db.persist_demo_debate(
        conn,
        DEMO,
        AGENTS,
        backend="ollama",
        simulated=False,
        model="ollama",
        user_name="local_user",
    )
    conn.close()

    debates = client.get("/api/debates").json()["debates"]
    assert [debate["id"] for debate in debates] == [user_debate_id]
    assert client.get(f"/api/debates/{seeded_id}").status_code == 404
    conn = db.connect(app_module.DB_PATH)
    assert conn.execute("SELECT COUNT(*) FROM users WHERE name='demo_user'").fetchone()[0] == 0
    conn.close()


def test_api_rejects_built_in_simulation_mode(client):
    r = client.post("/api/debates", json={
        "question": "Should we hire a designer or a developer?",
        "backend": "simulation",
    })
    assert r.status_code == 422
    assert "backend" in str(r.json()["detail"])


def test_api_lab(client):
    r = client.get("/api/lab")
    assert r.status_code == 200
    assert len(r.json()["summary"]) == 6
    r = client.post("/api/lab/run", json={"seed": 7, "shared_bias_rho": 0.3, "persist": True})
    assert r.status_code == 200
    data = r.json()
    assert data["meta"]["seed"] == 7 and data["meta"]["shared_bias_rho"] == pytest.approx(0.3)
    assert client.get("/api/db/summary").json()["counts"]["evaluations"] == 180


def test_api_agent_management_and_selection(client):
    listed = client.get("/api/agents")
    assert listed.status_code == 200
    assert len(listed.json()["agents"]) >= 7

    created = client.post("/api/agents", json={
        "slug": "domain_specialist",
        "name": "Domain Specialist",
        "role_prompt": "Evaluate domain-specific constraints and operational tradeoffs.",
        "provider": "ollama",
        "model": "llama3.2:3b",
        "active": True,
    })
    assert created.status_code == 200
    agent = created.json()
    assert agent["slug"] == "domain_specialist"
    assert agent["active"] is True

    updated = client.put(f"/api/agents/{agent['id']}", json={
        "slug": "domain_specialist",
        "name": "Operations Specialist",
        "role_prompt": "Evaluate operational constraints, staffing and delivery tradeoffs.",
        "provider": "xai",
        "model": "grok-3-mini",
        "active": False,
    })
    assert updated.status_code == 200
    assert updated.json()["name"] == "Operations Specialist"
    assert updated.json()["provider"] == "xai"
    assert updated.json()["active"] is False

    performance = client.get(f"/api/agents/{agent['id']}/performance")
    assert performance.status_code == 200
    assert performance.json()["appearances"] == 0


def test_api_app_builder_combines_advice_and_surfaces_agent_errors(client, monkeypatch, tmp_path):
    import app as app_module

    monkeypatch.setattr(app_module, "ROOT", tmp_path)
    monkeypatch.setattr(
        "app.check_ollama_status",
        lambda *args, **kwargs: {"available": True},
    )

    def mock_generate(_self, system, _user, json_mode=True):
        if "Jury / Chief Software Architect" in system:
            return json.dumps({
                "summary": "A simple starter app.",
                "plan": ["Create the app page."],
                "files": {"index.html": "<h1>Hello</h1>"},
                "risks": [],
                "assumptions": [],
                "tests": [],
                "next_steps": [],
            })
        if "Financial Analyst" in system:
            raise ConnectionError("Provider API key is missing")
        return json.dumps({
            "plan": ["Keep the first version small."],
            "files": {},
            "risks": [],
            "assumptions": [],
            "tests": ["Open the page in a browser."],
        })

    monkeypatch.setattr("council.llm.OllamaBackend.generate", mock_generate)
    response = client.post("/api/agent-sessions", json={
        "task": "Build a simple welcome page.",
        "agents": ["technology_architect", "financial_analyst"],
        "provider": "ollama",
    })
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["summary"] == "A simple starter app."
    assert result["files"]["index.html"] == "<h1>Hello</h1>"
    assert result["contributions"]["technology_architect"]["plan"]
    assert "Provider API key is missing" in result["contributions"]["financial_analyst"]["error"]
    session_id = response.json()["session_id"]
    followup = client.post(
        f"/api/agent-sessions/{session_id}/messages",
        json={"message": "Make the welcome page easier to use on a phone."},
    )
    assert followup.status_code == 200
    assert len(followup.json()["result"]["messages"]) == 4
    assert followup.json()["result"]["files"]["index.html"] == "<h1>Hello</h1>"
    sessions = client.get("/api/agent-sessions").json()["sessions"]
    assert sessions[0]["task"] == "Build a simple welcome page."

    saved = client.post(f"/api/agent-sessions/{session_id}/save")
    assert saved.status_code == 200
    assert saved.json()["path"] == f"generated_apps/session-{session_id}/version-1"
    assert (tmp_path / saved.json()["path"] / "index.html").read_text(encoding="utf-8") == "<h1>Hello</h1>"
    second_save = client.post(f"/api/agent-sessions/{session_id}/save")
    assert second_save.status_code == 200
    assert second_save.json()["path"].endswith("version-2")

    conn = db.connect(app_module.DB_PATH)
    row = conn.execute("SELECT result_json FROM agent_sessions WHERE id=?", (session_id,)).fetchone()
    saved_result = json.loads(row["result_json"])
    saved_result["files"] = {"../escape.txt": "unsafe"}
    conn.execute(
        "UPDATE agent_sessions SET result_json=? WHERE id=?",
        (json.dumps(saved_result), session_id),
    )
    conn.commit()
    conn.close()
    unsafe_save = client.post(f"/api/agent-sessions/{session_id}/save")
    assert unsafe_save.status_code == 422
    assert not (tmp_path / "escape.txt").exists()
    assert not (tmp_path / "generated_apps" / f"session-{session_id}" / "version-3").exists()
    saved_result["files"] = {}
    conn = db.connect(app_module.DB_PATH)
    conn.execute(
        "UPDATE agent_sessions SET result_json=? WHERE id=?",
        (json.dumps(saved_result), session_id),
    )
    conn.commit()
    conn.close()
    assert client.post(f"/api/agent-sessions/{session_id}/save").status_code == 422


def test_auto_provider_assignment_uses_every_configured_provider(monkeypatch):
    import app as app_module

    providers = {
        "openai": {"configured": True},
        "gemini": {"configured": True},
        "anthropic": {"configured": True},
        "xai": {"configured": True},
    }
    monkeypatch.setattr(app_module, "provider_status", lambda: providers)
    monkeypatch.setattr(
        app_module,
        "check_ollama_status",
        lambda *args, **kwargs: {"available": False},
    )
    slugs = ["technology_architect", "financial_analyst", "security_expert"]
    specs = {
        **{slug: {"provider": "ollama", "model": None} for slug in slugs},
        "jury": {"provider": "ollama", "model": None},
    }
    resolved, used = app_module._assign_providers(specs, slugs, "auto")
    assert [resolved[slug]["provider"] for slug in slugs] == ["openai", "gemini", "anthropic"]
    assert "xai" in used
