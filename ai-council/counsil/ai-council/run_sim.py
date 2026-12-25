#!/usr/bin/env python3
"""Run the full AI Council simulation: demo debate, database, Evaluation Lab, charts, dashboard."""

from __future__ import annotations

import json
import time
from pathlib import Path

from council import db
from council.charts import plot_argument_graph, plot_eval_lab, plot_opinion
from council.dashboard import build_dashboard
from council.demo import AGENTS, DEMO
from council.eval_lab import N_ITEMS, N_RUNS, SEED, run_lab

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"


def main() -> None:
    t0 = time.time()
    DATA.mkdir(exist_ok=True)

    # 1. Evaluation Lab simulation
    lab = run_lab()
    print(f"[1/4] Lab simulated: {N_ITEMS} items x {N_RUNS} runs x {len(lab['summary'])} conditions (seed {SEED})")
    for s in lab["summary"]:
        print(
            f"      {s['label']:32s} acc={s['accuracy']:.1%}  "
            f"evidence={s['evidence_q']:.2f}  contradict={s['contradiction_q']:.2f}  "
            f"coverage={s['coverage']:.2f}  reasoning={s['reasoning_q']:.2f}  "
            f"tokens={s['tokens']:,.0f}  time={s['seconds']:.0f}s"
        )

    # 2. Database (demo debate + persisted Lab evaluations)
    db_path = DATA / "council.sqlite"
    if db_path.exists():
        db_path.unlink()
    conn = db.connect(db_path)
    try:
        db.init_db(conn)
        debate_id = db.persist_demo_debate(
            conn, DEMO, AGENTS, backend="simulation", simulated=True, model=None
        )
        n_eval = db.persist_lab_evaluations(conn, lab, replace_existing=True)
        counts = db.table_counts(conn)
    finally:
        conn.close()
    print(f"[2/4] debate_id={debate_id} & {n_eval} evaluation rows persisted: {counts}")

    # 3. Charts
    images = {
        "eval_lab": DATA / "eval_lab.png",
        "opinion_evolution": DATA / "opinion_evolution.png",
        "argument_graph": DATA / "argument_graph.png",
    }
    plot_eval_lab(lab, str(images["eval_lab"]))
    plot_opinion(DEMO, str(images["opinion_evolution"]))
    plot_argument_graph(DEMO, str(images["argument_graph"]))
    print("[3/4] charts written to", DATA)

    # 4. Results JSON + interactive dashboard
    lab_public = {k: v for k, v in lab.items() if k != "item_summary"}
    (DATA / "results.json").write_text(
        json.dumps({"demo": DEMO, "lab": lab_public, "db_counts": counts}, indent=2),
        encoding="utf-8",
    )
    build_dashboard(DEMO, lab, counts, images, ROOT / "dashboard.html")
    print(f"[4/4] dashboard.html written ({ROOT / 'dashboard.html'}) in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
