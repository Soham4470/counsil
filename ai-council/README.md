# AI Council

A runnable build of the decision core for **AI Council, an explainable multi-agent decision intelligence platform**.
It runs the six-agent debate with a Devil's Advocate and a Jury, stores everything in the ten-table SQLite schema from the synopsis, and runs an Evaluation Lab that compares:

| Condition | What it adds |
|---|---|
| Single AI | one call, one answer |
| Independent panel | six role agents answer alone, majority vote |
| AI Council | six roles, 2 debate rounds, evidence check, Devil's Advocate, Jury |
| Council, 1 round | ablation: debate depth |
| Council, no Devil's Advocate | ablation: remove the critic |
| Council, no evidence check | ablation: remove claim verification |

## Important: what is simulated

No language model was called while building this prototype. There is no preloaded debate; start one from **+ New Debate**. The Evaluation Lab:

- uses a probabilistic simulator (`council/eval_lab.py`) with a shared-error rate, a verification model, and simulated token and time costs.

The metric definitions, statistics (Wilson intervals, paired exact McNemar tests), database, and charts are real code. Do not present the Lab numbers as evidence about real models.

## Run the application

```bash
cd ai-council
pip install -r requirements.txt
python3 run_sim.py                  # builds dashboard, database and charts (~4 s)
uvicorn app:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` for the dashboard. Interactive API docs are at `http://localhost:8000/docs`.
Live debates and app builds need at least one configured provider. New installations start with an empty debate history.

The dashboard has two main modes:

- **Debates & Council** keeps debate history, plain-language summaries, each AI's response, comparisons, and team settings together.
- **App Builder** starts a coding chat: ask for an app, request changes in follow-up messages, review each AI's advice, and copy, download, or explicitly save the updated files as a new workspace version.

Live debates and app builds can use OpenAI, Google Gemini, Anthropic, xAI, and Ollama. In **App Builder**, Auto distributes selected agents across every configured provider. The keys are loaded from the local `.env` file and are never returned by the API.

Copy `.env.example` to `.env` and replace its placeholders with your provider keys, then restart the server. `.env` is ignored by Git. Any real keys previously placed in `.env.example` should be revoked and replaced before use.
Saved builder projects go under `generated_apps/session-<id>/version-<n>` and do not overwrite the app's source files.

Or run only the static simulation (no server):

```bash
python3 run_sim.py
```

Outputs:

- `dashboard.html`: self-contained dashboard (open in any browser)
- `data/eval_lab.png`
- `data/council.sqlite`: database with saved debates and Evaluation Lab results
- `data/results.json`: all results

### API

| Method | Path | What it does |
|---|---|---|
| GET | `/` | interactive dashboard page |
| GET | `/api/health` | service, SQLite counts, and connected provider status |
| GET | `/api/db/summary` | table counts, stored debates, and evaluation aggregates |
| GET | `/api/debates` | list stored debates |
| GET | `/api/debates/{id}` | one debate: rounds, turns, claims, evidence, graph, Jury report |
| GET | `/api/debates/{id}/export` | download report (`?format=markdown`, `json`, or `pdf`) |
| DELETE | `/api/debates/{id}` | delete a stored debate and its dependent rows |
| POST | `/api/debates` | run a live debate: `{question, options, context, rounds, backend: "auto", provider, agents}` |
| GET | `/api/debates/status/{run_id}` | live AI debate progress |
| GET | `/api/agents` | list persistent agent configurations |
| POST | `/api/agents` | add an agent |
| PUT | `/api/agents/{id}` | edit or activate/deactivate an agent |
| GET | `/api/agents/{id}/performance` | agent appearance and confidence statistics |
| POST | `/api/agent-sessions` | start a multi-provider app-building session |
| GET | `/api/agent-sessions` | list saved app-building sessions |
| GET | `/api/agent-sessions/{id}` | retrieve one saved app-building session |
| POST | `/api/agent-sessions/{id}/messages` | continue an app-building coding chat |
| POST | `/api/agent-sessions/{id}/save` | save generated files as a new version under `generated_apps/` |
| GET | `/api/lab` | Evaluation Lab results |
| POST | `/api/lab/run` | re-run the Lab simulation with `{seed, shared_bias_rho, persist}` |

Example:

```bash
curl -X POST http://localhost:8000/api/debates \
  -H "Content-Type: application/json" \
  -d '{"question": "Should our team build or buy a scheduling tool?", "backend": "auto", "provider": "auto"}'
```

### Tests

```bash
python3 -m pytest tests/test_core.py -q --import-mode=importlib
```

### Configuration

| Variable | Default | Purpose |
|---|---|---|
| `OLLAMA_URL` | `http://localhost:11434` | Ollama server used by live debates |
| `OLLAMA_MODEL` | `llama3.2:3b` | Default local model |
| `OPENAI_API_KEY` | unset | OpenAI / ChatGPT access |
| `GOOGLE_API_KEY` | unset | Google Gemini access |
| `ANTHROPIC_API_KEY` | unset | Anthropic Claude access |
| `XAI_API_KEY` | unset | xAI Grok access |

Saved debates are stored in `data/council.sqlite`. The database is initialized and migrated automatically on startup; any old built-in demo debate is removed while user-created debates are preserved.

### Docker

```bash
docker build -t ai-council .
docker run -p 8000:8000 ai-council
```

## Layout

```
ai-council/
  app.py                  FastAPI application: dashboard, debates API, Lab API
  run_sim.py              orchestrates: database -> Lab -> charts -> dashboard
  dashboard.html          generated, self-contained UI
  Dockerfile, requirements.txt, .gitignore
  council/
    demo.py               default agents and prompt roles
    schema.sql            ten tables: users, agents, debates, debate_participants,
                          debate_rounds, messages, arguments, evidence, evaluations, final_reports
    db.py                 SQLite persistence + load_debate roundtrip
    eval_lab.py           simulated conditions, metric definitions, Wilson CI, McNemar test
    charts.py             chart rendering (220 dpi, white background)
    dashboard.py          HTML template for the dashboard
    llm.py                Ollama client + prompt templates (not exercised in the sandbox)
    orchestrator.py       live debate flow + Pydantic validation + graph builder (needs Ollama)
  tests/test_core.py      pytest suite
  data/                   generated outputs (sqlite, png, results.json)
```

## How the simulator works

Each of 30 synthetic items has a difficulty value. For each run:

1. With probability 0.22 a shared wrong prior misleads the agents together (correlated error).
   Otherwise an agent is right with probability sigmoid(1.3 - 2.6 x difficulty - 0.1).
2. Claims are verified with probability 0.85 when the agent is right and 0.50 when wrong.
3. Each debate round, unverified agents lose confidence and may switch toward the side with
   stronger verified support; the Devil's Advocate challenges the current plurality side.
4. The Jury picks the side with higher confidence weighted by verified claims (panel: majority vote).
5. Simulated cost: 480 tokens and 9 s per call; calls = agents x (1 + rounds) + 1 for the Jury.

30 items x 60 runs = 1,800 paired runs per condition (seed 20261224).

## Headline results (simulated)

- Single AI 39.6%, independent panel 42.5%, AI Council 56.4%.
- Council vs single: 453 runs better / 150 worse, p < 0.001 (exact McNemar).
- Removing the evidence check drops the council to 39.3%: in this model the gain comes from verification, not from talking.
- The Devil's Advocate does not change accuracy (56.4% either way) but raises contradiction detection from 0.27 to 0.78.
- One debate round is statistically indistinguishable from two (55.7% vs 56.4%, p = 0.28) at about 37% lower cost.
- Full council costs about 23x the tokens of one call and about 21x the simulated time.

## Swapping in the real model

1. On a laptop with Ollama running (`ollama pull llama3.2:3b`), fill in `run_council(question, backend)` using
   `council/llm.py`: opening prompts, debate prompts on the transcript, then the Jury prompt. Validate every
   response with a Pydantic model (position, confidence, statement, claims).
2. Replace `simulate_condition` with real runs. Keep the metric names (`correct`, `evidence_q`,
   `contradiction_q`, `coverage`, `reasoning_q`, `tokens`, `seconds`) so the statistics, charts and dashboard
   work unchanged, and write the rows into the `evaluations` table.
3. For real benchmark items, replace `make_items` with items that have a known best answer and a written rubric.

## Not built yet

- React + TypeScript frontend: the UI here is the generated dashboard; the API is ready for a React client.
- LangGraph orchestration: the round structure in `demo.py` and `orchestrator.py` maps directly onto a graph
  with nodes `analyse -> [debate round] -> [debate round] -> jury -> report`.
- Retrieval, so evidence can be `verified` with a real source instead of `assumption`.
- Live runs against Ollama were not tested in the build sandbox (no server or GPU there).
