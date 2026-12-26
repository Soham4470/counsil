"""Evaluation Lab simulation: single AI vs independent panel vs AI Council.

IMPORTANT: this module is a SIMULATION. No language model is called and no
real benchmark questions are scored. Each item is summarised by a difficulty
value and each agent turn is generated from a small probabilistic model:

  * an agent answers correctly with probability sigmoid(base_logit + ability),
  * a shared "common wrong prior" (rho = 0.22) makes all agents err together,
    which is the correlated-bias failure mode the synopsis warns about,
  * a claim is verified (evidence check) with probability 0.85 when the agent
    is right and 0.50 when it is wrong,
  * the devil's advocate challenges the current plurality answer,
  * the Jury aggregates confidence weighted by verified claims.

Swap `simulate_condition` for real runs (Ollama + rubric scoring) to get real
numbers; the metric definitions below are the contract that a real scorer
should satisfy.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np

N_ITEMS = 30
N_RUNS = 60
SEED = 20261224
TOKENS_PER_CALL = 480
SECONDS_PER_CALL = 9.0          # simulated local 7B generation on a laptop
SHARED_BIAS_RHO = 0.22
N_ISSUES = 5


@dataclass(frozen=True)
class Condition:
    name: str
    label: str
    n_agents: int
    rounds: int
    verify: bool
    devil: bool
    jury: bool
    note: str


CONDITIONS = [
    Condition("single", "Single AI", 1, 0, False, False, False,
              "One model, one answer."),
    Condition("panel", "Independent panel", 6, 0, False, False, False,
              "Six role agents answer independently; majority vote."),
    Condition("council", "AI Council", 6, 2, True, True, True,
              "Six roles, two debate rounds, evidence check, devil's advocate, Jury."),
    Condition("council_1round", "Council, 1 round", 6, 1, True, True, True,
              "Ablation: debate depth."),
    Condition("council_no_devil", "Council, no Devil's Advocate", 6, 2, True, False, True,
              "Ablation: remove the critic."),
    Condition("council_no_evidence", "Council, no evidence check", 6, 2, False, True, True,
              "Ablation: remove claim verification."),
]


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def make_items(seed: int = SEED) -> list[dict]:
    rng = np.random.default_rng(seed)
    categories = ["build vs buy", "hiring", "cloud architecture", "data and privacy",
                  "budget allocation", "tooling choice"]
    items = []
    for i in range(N_ITEMS):
        difficulty = float(rng.beta(2.2, 2.2))          # 0 easy .. 1 hard
        items.append({
            "id": f"Q{i + 1:02d}",
            "category": categories[i % len(categories)],
            "difficulty": round(difficulty, 3),
            "base_logit": 1.3 - 2.6 * difficulty,
            "has_contradiction": bool(rng.random() < 0.7),
            "n_issues": N_ISSUES,
        })
    return items


def _calls(cond: Condition) -> int:
    if cond.n_agents == 1:
        return 1
    return cond.n_agents * (1 + cond.rounds) + (1 if cond.jury else 0)


def simulate_condition(
    cond: Condition,
    items: list[dict],
    seed: int = SEED,
    shared_bias_rho: float = SHARED_BIAS_RHO,
) -> dict:
    """Return per-run metric arrays for one condition."""
    out = {k: [] for k in ("item", "correct", "evidence_q", "contradiction_q",
                           "coverage", "reasoning_q", "tokens", "seconds")}
    calls = _calls(cond)
    tokens = calls * TOKENS_PER_CALL * (1.0 + 0.10 * cond.rounds)
    seconds = calls * SECONDS_PER_CALL * (1.0 + 0.12 * cond.rounds) + 0.5

    for ii, item in enumerate(items):
        for r in range(N_RUNS):
            rng = np.random.default_rng([seed, ii, r])
            n = cond.n_agents
            base = item["base_logit"]

            shared = rng.random() < shared_bias_rho

            if n == 1:
                # the same shared wrong prior (misleading framing of the item) can
                # mislead a lone model as well
                correct = (rng.random() > 0.85) if shared else (rng.random() < _sigmoid(base - 0.10))
                ans = np.array([correct])
                conf = np.array([np.clip(
                    rng.normal(0.70 if correct else 0.58, 0.11 if correct else 0.13), 0.3, 0.98)])
                ver = np.array([False])
            else:
                if shared:
                    # common wrong prior: most agents err together
                    correct = rng.random(n) > 0.85
                else:
                    correct = rng.random(n) < _sigmoid(base - 0.10)
                conf = np.clip(
                    np.where(correct, rng.normal(0.70, 0.11, n), rng.normal(0.58, 0.13, n)),
                    0.30, 0.98)
                ver = rng.random(n) < np.where(correct, 0.85, 0.50)
                if not cond.verify:
                    ver = np.zeros(n, dtype=bool)
                ans = correct.copy()

                # ---- debate rounds ----
                for rd in range(cond.rounds):
                    for i in range(n):
                        if ver[i]:
                            continue
                        s1 = float((conf * np.where(ver, 1.0, 0.45))[ans].sum())
                        s0 = float((conf * np.where(ver, 1.0, 0.45))[~ans].sum())
                        own, other = (s1, s0) if ans[i] else (s0, s1)
                        p_flip = _sigmoid((other - own) / (0.9 * n)) * (0.55 if cond.verify else 0.40)
                        if rng.random() < p_flip:
                            ans[i] = not ans[i]
                        conf[i] -= 0.10
                    if cond.devil:
                        # challenges the current plurality side; weakly held, unverified
                        # backers waver
                        plurality = ans.sum() >= n / 2
                        for i in range(n):
                            if ans[i] == plurality and not ver[i]:
                                if rng.random() < 0.30:
                                    ans[i] = not ans[i]
                                conf[i] -= 0.08
                        conf = np.clip(conf, 0.20, 0.98)

                # ---- aggregation ----
                w = conf * np.where(ver, 1.0, 0.45)
                if cond.jury:
                    s_c, s_w = float(w[ans].sum()), float(w[~ans].sum())
                    final = s_c >= s_w
                else:  # majority vote (panel)
                    votes = int(ans.sum())
                    if votes * 2 == n:
                        final = float(conf[ans].sum()) >= float(conf[~ans].sum())
                    else:
                        final = votes > n / 2

            if n == 1:
                final = bool(ans[0])

            # ---- rubric-style metrics (0..1) ----
            if n == 1:
                evid = float(np.clip(0.40 + rng.normal(0, 0.05), 0, 1))
                contra = 1.0 if (item["has_contradiction"] and rng.random() < 0.05) else 0.0
                cov = float(np.clip(1 - (1 - 0.34) ** 1 + rng.normal(0, 0.05), 0, 1))
            else:
                backers = ans == final
                ver_share = float(ver[backers].mean()) if backers.any() else 0.0
                evid = float(np.clip(0.35 + 0.55 * ver_share + rng.normal(0, 0.04), 0, 1))
                if item["has_contradiction"]:
                    if cond.devil and cond.rounds >= 1:
                        p_det = 0.80
                    elif cond.devil:
                        p_det = 0.20
                    else:
                        p_det = 0.28 if cond.verify else 0.10
                    contra = 1.0 if rng.random() < p_det else 0.0
                else:
                    contra = 0.0
                contributors = n + 2 * cond.rounds
                cov = float(np.clip(1 - (1 - 0.22) ** contributors + rng.normal(0, 0.03), 0, 1))
            reasoning = float(np.clip(
                0.40 * evid + 0.30 * cov + 0.20 * contra + 0.10 * (0.5 + 0.5 * final)
                + rng.normal(0, 0.03), 0, 1))

            out["item"].append(item["id"])
            out["correct"].append(int(bool(final)))
            out["evidence_q"].append(evid)
            out["contradiction_q"].append(contra)
            out["coverage"].append(cov)
            out["reasoning_q"].append(reasoning)
            out["tokens"].append(tokens)
            out["seconds"].append(seconds)

    for k in out:
        out[k] = np.asarray(out[k])
    return out


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def mcnemar_exact(x: np.ndarray, y: np.ndarray) -> tuple[int, int, float]:
    """Exact McNemar test on paired binary outcomes.

    Returns (n_x_only, n_y_only, p) where n_x_only counts runs where x is
    correct and y is wrong.
    """
    from scipy.stats import binomtest
    n_x_only = int(np.sum((x == 1) & (y == 0)))
    n_y_only = int(np.sum((x == 0) & (y == 1)))
    if n_x_only + n_y_only == 0:
        return n_x_only, n_y_only, 1.0
    p = binomtest(min(n_x_only, n_y_only), n_x_only + n_y_only, 0.5).pvalue
    return n_x_only, n_y_only, float(p)


def run_lab(
    items: list[dict] | None = None,
    seed: int = SEED,
    shared_bias_rho: float = SHARED_BIAS_RHO,
) -> dict:
    shared_bias_rho = float(np.clip(shared_bias_rho, 0.0, 0.8))
    items = items or make_items(seed)
    runs = {}
    summary = []
    item_summary = []
    for cond in CONDITIONS:
        res = simulate_condition(cond, items, seed, shared_bias_rho=shared_bias_rho)
        runs[cond.name] = res
        n = len(res["correct"])
        k = int(res["correct"].sum())
        lo, hi = wilson_ci(k, n)
        contra_mask = np.array([next(i["has_contradiction"] for i in items if i["id"] == x)
                                for x in res["item"]])
        contra = res["contradiction_q"][contra_mask]

        def mean_ci(x):
            return float(x.mean()), float(1.96 * x.std(ddof=1) / np.sqrt(len(x)))

        row = {
            "name": cond.name, "label": cond.label, "note": cond.note,
            "n": n, "calls": _calls(cond),
            "accuracy": k / n, "accuracy_lo": lo, "accuracy_hi": hi,
            "evidence_q": mean_ci(res["evidence_q"])[0],
            "evidence_ci": mean_ci(res["evidence_q"])[1],
            "contradiction_q": float(contra.mean()) if len(contra) else float("nan"),
            "coverage": mean_ci(res["coverage"])[0],
            "reasoning_q": mean_ci(res["reasoning_q"])[0],
            "tokens": float(res["tokens"].mean()),
            "seconds": float(res["seconds"].mean()),
        }
        summary.append(row)

        # Compact per-item aggregated rows for the SQLite evaluations table.
        for item in items:
            mask = res["item"] == item["id"]
            item_summary.append({
                "condition": cond.name,
                "item_id": item["id"],
                "accuracy": round(float(res["correct"][mask].mean()), 4),
                "evidence_q": round(float(res["evidence_q"][mask].mean()), 4),
                "contradiction_q": round(float(res["contradiction_q"][mask].mean()), 4),
                "coverage": round(float(res["coverage"][mask].mean()), 4),
                "reasoning_q": round(float(res["reasoning_q"][mask].mean()), 4),
                "tokens": float(res["tokens"][mask].mean()),
                "seconds": float(res["seconds"][mask].mean()),
            })

    # paired comparisons against the full council
    council = runs["council"]["correct"]
    tests = []
    for name in ("single", "panel", "council_1round", "council_no_devil", "council_no_evidence"):
        b, c, p = mcnemar_exact(council, runs[name]["correct"])
        tests.append({
            "vs": name, "council_wins": b, "other_wins": c, "p_value": p,
        })

    return {
        "meta": {
            "simulated": True,
            "n_items": len(items),
            "n_runs_per_item": N_RUNS,
            "n_runs_total_per_condition": len(items) * N_RUNS,
            "seed": seed,
            "shared_bias_rho": round(shared_bias_rho, 4),
            "tokens_per_call": TOKENS_PER_CALL,
            "seconds_per_call": SECONDS_PER_CALL,
            "note": "Synthetic simulation; no LLM was called and no real benchmark was scored.",
        },
        "items": items,
        "summary": summary,
        "item_summary": item_summary,
        "tests": tests,
        "conditions": [asdict(c) for c in CONDITIONS],
    }
