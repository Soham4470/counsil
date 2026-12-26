-- AI Council database schema (SQLite)
-- Mirrors Section 11 of the synopsis.

CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS agents (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    slug         TEXT UNIQUE NOT NULL,
    name         TEXT NOT NULL,
    role_prompt  TEXT NOT NULL,
    provider     TEXT NOT NULL DEFAULT 'ollama',
    model        TEXT,
    active       INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS debates (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER REFERENCES users(id),
    question     TEXT NOT NULL,
    context      TEXT NOT NULL DEFAULT '',
    options_json TEXT,
    mode         TEXT NOT NULL DEFAULT 'council',
    backend      TEXT NOT NULL DEFAULT 'simulation',
    simulated    INTEGER NOT NULL DEFAULT 1,
    model        TEXT,
    status       TEXT NOT NULL DEFAULT 'completed',
    graph_json   TEXT,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS debate_participants (
    debate_id  INTEGER NOT NULL REFERENCES debates(id) ON DELETE CASCADE,
    agent_id   INTEGER NOT NULL REFERENCES agents(id),
    PRIMARY KEY (debate_id, agent_id)
);

CREATE TABLE IF NOT EXISTS debate_rounds (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    debate_id  INTEGER NOT NULL REFERENCES debates(id) ON DELETE CASCADE,
    round_no   INTEGER NOT NULL,
    phase      TEXT NOT NULL,            -- opening | debate | final
    label      TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    round_id   INTEGER NOT NULL REFERENCES debate_rounds(id) ON DELETE CASCADE,
    agent_id   INTEGER NOT NULL REFERENCES agents(id),
    content    TEXT NOT NULL,
    position   TEXT,                     -- option label the agent currently backs
    confidence REAL,                     -- 0..1 self-reported confidence
    replies_to TEXT,                     -- slug of agent replied to, if any
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS arguments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id    INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    stance        TEXT NOT NULL,         -- supports | attacks
    topic         TEXT NOT NULL,
    target_arg_id INTEGER REFERENCES arguments(id) ON DELETE SET NULL,
    text          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    argument_id INTEGER NOT NULL REFERENCES arguments(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,           -- verified | assumption | unsupported
    source      TEXT,
    note        TEXT
);

CREATE TABLE IF NOT EXISTS evaluations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    debate_id       INTEGER REFERENCES debates(id) ON DELETE SET NULL,
    condition       TEXT NOT NULL,       -- single | panel | council | ablation name
    item_id         TEXT,
    objective       REAL,                -- correct / incorrect (or mean accuracy)
    evidence_q      REAL,
    contradiction_q REAL,
    coverage        REAL,
    reasoning_q     REAL,
    tokens          INTEGER,
    seconds         REAL
);

CREATE TABLE IF NOT EXISTS final_reports (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    debate_id      INTEGER NOT NULL REFERENCES debates(id) ON DELETE CASCADE,
    recommendation TEXT NOT NULL,
    report_json    TEXT NOT NULL,
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS agent_sessions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER REFERENCES users(id),
    task            TEXT NOT NULL,
    brief_json      TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'running',
    result_json     TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS model_usage (
    usage_day TEXT PRIMARY KEY,
    calls     INTEGER NOT NULL CHECK (calls >= 0)
);
