#!/usr/bin/env python3
"""Build the Evaluation Lab data, database snapshot, charts, and dashboard."""

from __future__ import annotations

import json
import time
from pathlib import Path

from council import db
from council.charts import plot_eval_lab
from council.dashboard import build_dashboard
from council.demo import AGENTS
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

    # 2. Update the Lab data without replacing saved user debates.
    db_path = DATA / "council.sqlite"
    conn = db.connect(db_path)
    try:
        db.init_db(conn)
        db.ensure_default_agents(conn, AGENTS)
        db.remove_seeded_demo_debates(conn)
        n_eval = db.persist_lab_evaluations(conn, lab, replace_existing=True)
        counts = db.table_counts(conn)
    finally:
        conn.close()
    print(f"[2/4] {n_eval} evaluation rows persisted: {counts}")

    # 3. Evaluation Lab chart
    images = {"eval_lab": DATA / "eval_lab.png"}
    plot_eval_lab(lab, str(images["eval_lab"]))
    print("[3/4] charts written to", DATA)

    # 4. Results JSON + interactive dashboard, with no preloaded debate.
    lab_public = {k: v for k, v in lab.items() if k != "item_summary"}
    (DATA / "results.json").write_text(
        json.dumps({"lab": lab_public, "db_counts": counts}, indent=2),
        encoding="utf-8",
    )
    build_dashboard(lab, counts, images, ROOT / "dashboard.html")
    print(f"[4/4] dashboard.html written ({ROOT / 'dashboard.html'}) in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
