"""SQLite persistence, migrations, and report export helpers for AI Council."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")

TABLES = [
    "users",
    "agents",
    "debates",
    "debate_participants",
    "debate_rounds",
    "messages",
    "arguments",
    "evidence",
    "evaluations",
    "final_reports",
    "agent_sessions",
]

# Additive column migrations so older SQLite files upgrade cleanly.
_MIGRATIONS = [
    ("debates", "context", "TEXT NOT NULL DEFAULT ''"),
    ("debates", "options_json", "TEXT"),
    ("debates", "backend", "TEXT NOT NULL DEFAULT 'simulation'"),
    ("debates", "simulated", "INTEGER NOT NULL DEFAULT 1"),
    ("debates", "model", "TEXT"),
    ("debates", "graph_json", "TEXT"),
    ("debate_rounds", "label", "TEXT"),
    ("messages", "replies_to", "TEXT"),
    ("agents", "provider", "TEXT NOT NULL DEFAULT 'ollama'"),
    ("agents", "model", "TEXT"),
    ("agents", "active", "INTEGER NOT NULL DEFAULT 1"),
]

_PHASE_LABELS = {
    "opening": "Independent analysis",
    "debate": "Challenge and response",
    "final": "Final positions",
}


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    for table, col, ddl in _MIGRATIONS:
        existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if col not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
    conn.commit()


def ensure_default_agents(conn: sqlite3.Connection, agents: list[tuple[str, str, str]]) -> None:
    conn.executemany(
        "INSERT OR IGNORE INTO agents (slug, name, role_prompt) VALUES (?, ?, ?)",
        agents,
    )
    conn.commit()


def _get_or_create_user(conn: sqlite3.Connection, name: str) -> int:
    row = conn.execute("SELECT id FROM users WHERE name = ? ORDER BY id LIMIT 1", (name,)).fetchone()
    if row is not None:
        return int(row["id"])
    cur = conn.execute("INSERT INTO users (name) VALUES (?)", (name,))
    return int(cur.lastrowid)


def persist_demo_debate(
    conn: sqlite3.Connection,
    demo: dict,
    agents: list[tuple],
    *,
    backend: str = "simulation",
    simulated: bool = True,
    model: str | None = None,
    user_name: str = "demo_user",
) -> int:
    """Write one debate (rounds, messages, arguments, evidence, graph, report) to SQLite."""
    user_id = _get_or_create_user(conn, user_name)

    agent_ids: dict[str, int] = {}
    for slug, name, prompt in agents:
        row = conn.execute("SELECT id FROM agents WHERE slug = ?", (slug,)).fetchone()
        if row is None:
            cur = conn.execute(
                "INSERT INTO agents (slug, name, role_prompt) VALUES (?, ?, ?)",
                (slug, name, prompt),
            )
            agent_ids[slug] = int(cur.lastrowid)
        else:
            agent_ids[slug] = int(row["id"])

    options = demo.get("options") or list(demo.get("jury", {}).get("scores", {}).keys()) or None
    graph_json = json.dumps(demo["graph"]) if demo.get("graph") else None

    cur = conn.execute(
        "INSERT INTO debates (user_id, question, context, options_json, mode, backend, simulated, model, status, graph_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            user_id,
            demo["question"],
            demo.get("context", ""),
            json.dumps(options) if options else None,
            "council",
            backend,
            1 if simulated else 0,
            model,
            "completed",
            graph_json,
        ),
    )
    debate_id = int(cur.lastrowid)

    for slug in agent_ids:
        conn.execute(
            "INSERT OR IGNORE INTO debate_participants (debate_id, agent_id) VALUES (?, ?)",
            (debate_id, agent_ids[slug]),
        )

    for rnd in demo["rounds"]:
        label = rnd.get("label") or _PHASE_LABELS.get(rnd["phase"], f"Round {rnd['round_no']}")
        cur = conn.execute(
            "INSERT INTO debate_rounds (debate_id, round_no, phase, label) VALUES (?, ?, ?, ?)",
            (debate_id, rnd["round_no"], rnd["phase"], label),
        )
        round_id = int(cur.lastrowid)
        for turn in rnd["turns"]:
            slug = turn["agent"]
            if slug not in agent_ids:
                cur_a = conn.execute(
                    "INSERT INTO agents (slug, name, role_prompt) VALUES (?, ?, ?)",
                    (slug, slug.replace("_", " ").title(), "Custom council participant."),
                )
                agent_ids[slug] = int(cur_a.lastrowid)
            cur = conn.execute(
                "INSERT INTO messages (round_id, agent_id, content, position, confidence, replies_to) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    round_id,
                    agent_ids[slug],
                    turn["statement"],
                    turn.get("position"),
                    turn.get("confidence"),
                    turn.get("replies_to"),
                ),
            )
            msg_id = int(cur.lastrowid)
            for claim in turn.get("claims", []):
                ev_kind = claim.get("evidence", "assumption")
                note = claim.get("note") or (
                    "Verified source attached."
                    if ev_kind == "verified"
                    else "No external source retrieved; working assumption."
                )
                cur = conn.execute(
                    "INSERT INTO arguments (message_id, stance, topic, text) VALUES (?, ?, ?, ?)",
                    (msg_id, claim.get("stance", "supports"), claim.get("topic", "general"), claim["text"]),
                )
                conn.execute(
                    "INSERT INTO evidence (argument_id, kind, source, note) VALUES (?, ?, ?, ?)",
                    (int(cur.lastrowid), ev_kind, claim.get("source"), note),
                )

    jury = demo["jury"]
    conn.execute(
        "INSERT INTO final_reports (debate_id, recommendation, report_json) VALUES (?, ?, ?)",
        (debate_id, jury.get("recommendation", ""), json.dumps(jury)),
    )
    conn.commit()
    return debate_id


def persist_lab_evaluations(
    conn: sqlite3.Connection,
    lab: dict,
    *,
    replace_existing: bool = True,
    debate_id: int | None = None,
) -> int:
    """Persist per-item aggregated Evaluation Lab rows into the evaluations table."""
    if replace_existing:
        conn.execute("DELETE FROM evaluations WHERE debate_id IS NULL")

    rows = lab.get("item_summary")
    inserted = 0
    if rows:
        conn.executemany(
            "INSERT INTO evaluations "
            "(debate_id, condition, item_id, objective, evidence_q, contradiction_q, coverage, reasoning_q, tokens, seconds) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    debate_id,
                    r["condition"],
                    r["item_id"],
                    r["accuracy"],
                    r["evidence_q"],
                    r["contradiction_q"],
                    r["coverage"],
                    r["reasoning_q"],
                    int(round(r["tokens"])),
                    round(float(r["seconds"]), 2),
                )
                for r in rows
            ],
        )
        inserted = len(rows)
    else:
        for s in lab.get("summary", []):
            conn.execute(
                "INSERT INTO evaluations "
                "(debate_id, condition, item_id, objective, evidence_q, contradiction_q, coverage, reasoning_q, tokens, seconds) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    debate_id,
                    s["name"],
                    "SUMMARY",
                    s["accuracy"],
                    s["evidence_q"],
                    s["contradiction_q"],
                    s["coverage"],
                    s["reasoning_q"],
                    int(round(s["tokens"])),
                    round(float(s["seconds"]), 2),
                ),
            )
            inserted += 1
    conn.commit()
    return inserted


def table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    return {t: int(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in TABLES}


def list_agents(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, slug, name, role_prompt, provider, model, active "
        "FROM agents ORDER BY id"
    ).fetchall()
    return [
        {
            "id": r["id"],
            "slug": r["slug"],
            "name": r["name"],
            "role_prompt": r["role_prompt"],
            "provider": r["provider"] or "ollama",
            "model": r["model"],
            "active": bool(r["active"]),
        }
        for r in rows
    ]


def get_agent(conn: sqlite3.Connection, agent_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, slug, name, role_prompt, provider, model, active "
        "FROM agents WHERE id = ?",
        (agent_id,),
    ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "slug": row["slug"],
        "name": row["name"],
        "role_prompt": row["role_prompt"],
        "provider": row["provider"] or "ollama",
        "model": row["model"],
        "active": bool(row["active"]),
    }


def upsert_agent(
    conn: sqlite3.Connection,
    *,
    agent_id: int | None = None,
    slug: str,
    name: str,
    role_prompt: str,
    provider: str = "ollama",
    model: str | None = None,
    active: bool = True,
) -> dict:
    slug = slug.strip().lower().replace("-", "_").replace(" ", "_")
    if not slug or not name.strip() or not role_prompt.strip():
        raise ValueError("slug, name, and role_prompt are required")
    if agent_id is not None:
        conn.execute(
            "UPDATE agents SET slug=?, name=?, role_prompt=?, provider=?, model=?, active=? "
            "WHERE id=?",
            (
                slug,
                name.strip(),
                role_prompt.strip(),
                provider.strip().lower(),
                model.strip() if model and model.strip() else None,
                1 if active else 0,
                agent_id,
            ),
        )
    else:
        conn.execute(
            "INSERT INTO agents (slug, name, role_prompt, provider, model, active) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                slug,
                name.strip(),
                role_prompt.strip(),
                provider.strip().lower(),
                model.strip() if model and model.strip() else None,
                1 if active else 0,
            ),
        )
        agent_id = int(conn.execute("SELECT id FROM agents WHERE slug=?", (slug,)).fetchone()[0])
    conn.commit()
    result = get_agent(conn, int(agent_id))
    if result is None:
        raise RuntimeError("agent persistence failed")
    return result


def list_debates_summary(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT d.id, d.question, d.context, d.mode, d.backend, d.simulated, d.model, d.status, d.created_at, "
        "(SELECT recommendation FROM final_reports r WHERE r.debate_id = d.id ORDER BY r.id DESC LIMIT 1) AS recommendation, "
        "(SELECT COUNT(*) FROM debate_rounds dr WHERE dr.debate_id = d.id) AS rounds_count, "
        "(SELECT COUNT(*) FROM messages m JOIN debate_rounds dr ON dr.id = m.round_id WHERE dr.debate_id = d.id) AS messages_count "
        "FROM debates d ORDER BY d.id DESC"
    ).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        item["simulated"] = bool(item.get("simulated", 1))
        result.append(item)
    return result


def load_debate(conn: sqlite3.Connection, debate_id: int) -> dict | None:
    """Reassemble a debate (rounds, turns, claims, evidence, graph, report) from SQLite."""
    debate = conn.execute("SELECT * FROM debates WHERE id = ?", (debate_id,)).fetchone()
    if debate is None:
        return None

    report_row = conn.execute(
        "SELECT recommendation, report_json FROM final_reports WHERE debate_id = ? ORDER BY id DESC LIMIT 1",
        (debate_id,),
    ).fetchone()
    if report_row:
        jury = json.loads(report_row["report_json"])
        if "recommendation" not in jury:
            jury["recommendation"] = report_row["recommendation"]
    else:
        jury = {"recommendation": ""}

    rounds = []
    for rnd in conn.execute(
        "SELECT id, round_no, phase, label FROM debate_rounds WHERE debate_id = ? ORDER BY round_no, id",
        (debate_id,),
    ).fetchall():
        turns = []
        for msg in conn.execute(
            "SELECT m.id, m.content, m.position, m.confidence, m.replies_to, a.slug "
            "FROM messages m JOIN agents a ON a.id = m.agent_id WHERE m.round_id = ? ORDER BY m.id",
            (rnd["id"],),
        ).fetchall():
            claims = []
            for arg in conn.execute(
                "SELECT ar.id, ar.stance, ar.topic, ar.text, e.kind AS evidence, e.source, e.note "
                "FROM arguments ar LEFT JOIN evidence e ON e.argument_id = ar.id "
                "WHERE ar.message_id = ? ORDER BY ar.id",
                (msg["id"],),
            ).fetchall():
                claim = {
                    "topic": arg["topic"],
                    "stance": arg["stance"],
                    "text": arg["text"],
                    "evidence": arg["evidence"] or "assumption",
                }
                if arg["source"]:
                    claim["source"] = arg["source"]
                claims.append(claim)
            turn = {
                "agent": msg["slug"],
                "position": msg["position"],
                "confidence": msg["confidence"],
                "statement": msg["content"],
                "claims": claims,
            }
            if msg["replies_to"]:
                turn["replies_to"] = msg["replies_to"]
            turns.append(turn)
        label = rnd["label"] or _PHASE_LABELS.get(rnd["phase"], f"Round {rnd['round_no']}")
        rounds.append({"round_no": rnd["round_no"], "phase": rnd["phase"], "label": label, "turns": turns})

    options_raw = debate["options_json"]
    options = json.loads(options_raw) if options_raw else (list(jury.get("scores", {}).keys()) or None)

    graph = None
    if debate["graph_json"]:
        graph = json.loads(debate["graph_json"])
    else:
        from .orchestrator import build_graph
        graph = build_graph(rounds)

    return {
        "id": debate["id"],
        "question": debate["question"],
        "context": debate["context"] or "",
        "mode": debate["mode"],
        "backend": debate["backend"] or "simulation",
        "simulated": bool(debate["simulated"]) if debate["simulated"] is not None else True,
        "model": debate["model"],
        "status": debate["status"],
        "created_at": debate["created_at"],
        "options": options,
        "rounds": rounds,
        "jury": jury,
        "graph": graph,
    }


def delete_debate(conn: sqlite3.Connection, debate_id: int) -> bool:
    """Delete a debate and all dependent rows. Returns True if deleted."""
    exists = conn.execute("SELECT 1 FROM debates WHERE id = ?", (debate_id,)).fetchone()
    if exists is None:
        return False

    # Manual cascade guarantees cleanup even on connections without FK cascade.
    round_ids = [r["id"] for r in conn.execute("SELECT id FROM debate_rounds WHERE debate_id = ?", (debate_id,)).fetchall()]
    for rid in round_ids:
        msg_ids = [m["id"] for m in conn.execute("SELECT id FROM messages WHERE round_id = ?", (rid,)).fetchall()]
        for mid in msg_ids:
            arg_ids = [a["id"] for a in conn.execute("SELECT id FROM arguments WHERE message_id = ?", (mid,)).fetchall()]
            for aid in arg_ids:
                conn.execute("DELETE FROM evidence WHERE argument_id = ?", (aid,))
            conn.execute("DELETE FROM arguments WHERE message_id = ?", (mid,))
        conn.execute("DELETE FROM messages WHERE round_id = ?", (rid,))

    conn.execute("DELETE FROM debate_rounds WHERE debate_id = ?", (debate_id,))
    conn.execute("DELETE FROM debate_participants WHERE debate_id = ?", (debate_id,))
    conn.execute("DELETE FROM final_reports WHERE debate_id = ?", (debate_id,))
    conn.execute("UPDATE evaluations SET debate_id = NULL WHERE debate_id = ?", (debate_id,))
    conn.execute("DELETE FROM debates WHERE id = ?", (debate_id,))
    conn.commit()
    return True


def remove_seeded_demo_debates(conn: sqlite3.Connection) -> int:
    rows = conn.execute(
        "SELECT d.id FROM debates d JOIN users u ON u.id=d.user_id "
        "WHERE u.name='demo_user' AND d.backend='simulation' AND d.simulated=1"
    ).fetchall()
    for row in rows:
        delete_debate(conn, int(row["id"]))
    conn.execute(
        "DELETE FROM users WHERE name='demo_user' "
        "AND NOT EXISTS (SELECT 1 FROM debates WHERE user_id=users.id)"
    )
    conn.commit()
    return len(rows)


def export_debate_markdown(record: dict) -> str:
    """Format a stored debate record as a clean Markdown decision memo."""
    from .demo import AGENTS

    names = {slug: name for slug, name, _ in AGENTS}
    jury = record.get("jury", {})
    sim_label = "Simulated prototype output (no live LLM called)" if record.get("simulated", True) else f"Live model output ({record.get('model') or 'ollama'})"

    lines = [
        f"# AI Council Decision Report",
        "",
        f"**Question:** {record['question']}",
    ]
    if record.get("context"):
        lines.append(f"**Context:** {record['context']}")
    if record.get("options"):
        lines.append(f"**Options evaluated:** {', '.join(record['options'])}")
    lines.extend([
        f"**Source:** {sim_label}",
        f"**Date:** {record.get('created_at', 'N/A')}",
        "",
        "## Jury Recommendation",
        "",
        f"### {jury.get('recommendation', 'Undecided')}",
    ])
    if jury.get("headline"):
        lines.extend(["", jury["headline"]])

    if jury.get("scores"):
        lines.extend(["", "| Option | Jury Score |", "|---|---|"])
        for opt, score in jury["scores"].items():
            lines.append(f"| {opt} | {float(score):.2f} |")

    for heading, key in [
        ("Key Reasoning", "reasoning"),
        ("Advantages", "advantages"),
        ("Disadvantages", "disadvantages"),
        ("Risks & Mitigations", "risks"),
        ("Open Questions", "open_questions"),
    ]:
        items = jury.get(key) or []
        if items:
            lines.extend(["", f"### {heading}", ""])
            for idx, item in enumerate(items, 1):
                prefix = f"{idx}." if key == "reasoning" else "-"
                lines.append(f"{prefix} {item}")

    if jury.get("dissent"):
        lines.extend(["", "### Dissent & Minority Caveats", "", jury["dissent"]])

    lines.extend(["", "## Debate Transcript"])
    for rnd in record.get("rounds", []):
        lines.extend(["", f"### Round {rnd['round_no']}: {rnd.get('label', rnd['phase'])} ({rnd['phase']})", ""])
        for turn in rnd.get("turns", []):
            agent_name = names.get(turn["agent"], turn["agent"])
            reply = f" (replying to {names.get(turn['replies_to'], turn['replies_to'])})" if turn.get("replies_to") else ""
            conf = turn.get("confidence", 0.5)
            lines.append(f"**{agent_name}**{reply} — *{turn.get('position', 'Undecided')}* (confidence: {conf:.2f})")
            lines.append(f"> {turn['statement']}")
            for claim in turn.get("claims", []):
                lines.append(f"- `[{claim.get('stance', 'supports')} / {claim.get('evidence', 'assumption')}]` **{claim.get('topic', 'general')}:** {claim['text']}")
            lines.append("")

    return "\n".join(lines).strip() + "\n"
