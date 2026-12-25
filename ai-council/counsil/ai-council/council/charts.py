"""Publication-quality static charts for AI Council (matplotlib, 220 dpi)."""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np

NAVY = "#16324F"
RUST = "#C0562D"
TEAL = "#1F6E5C"
AMBER = "#B7791F"
SLATE = "#64748B"
INK = "#0F172A"
GRID = "#E5E7EB"
MUTED_BG = "#F8FAFC"

plt.rcParams.update({
    "font.size": 9.5,
    "font.family": "DejaVu Sans",
    "axes.edgecolor": "#CBD5E1",
    "axes.labelcolor": INK,
    "text.color": INK,
    "xtick.color": SLATE,
    "ytick.color": SLATE,
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#FFFFFF",
})


def _clean(ax, axis="y"):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def plot_eval_lab(lab: dict, path: str) -> None:
    summary = lab["summary"]
    labels = [s["label"] for s in summary]
    acc = np.array([s["accuracy"] for s in summary])
    lo = np.array([s["accuracy_lo"] for s in summary])
    hi = np.array([s["accuracy_hi"] for s in summary])
    colors = [
        TEAL if s["name"] == "council" else (RUST if s["name"] in ("single", "panel") else SLATE)
        for s in summary
    ]

    fig, axes = plt.subplots(1, 3, figsize=(14.8, 4.9))
    fig.patch.set_facecolor("#FFFFFF")

    # Panel A: Accuracy with 95% Wilson CI
    ax = axes[0]
    y = np.arange(len(labels))[::-1]
    ax.barh(y, acc, color=colors, height=0.60, edgecolor="none", alpha=0.95)
    ax.errorbar(acc, y, xerr=[acc - lo, hi - acc], fmt="none", ecolor=INK, capsize=3, linewidth=1.15)
    for yi, a, h in zip(y, acc, hi):
        ax.text(min(h + 0.025, 0.99), yi, f"{a:.1%}", va="center", fontsize=8.8, fontweight="bold", color=INK)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlim(0, 0.85)
    ax.set_xlabel("Accuracy (correct / total), 95% Wilson CI", fontsize=9)
    ax.set_title("A. Decision accuracy", loc="left", fontsize=11, fontweight="bold", pad=10, color=NAVY)
    _clean(ax, axis="x")

    # Panel B: Evidence quality & contradiction detection
    ax = axes[1]
    w = 0.37
    x = np.arange(len(labels))
    evid = np.array([s["evidence_q"] for s in summary])
    contra = np.array([s["contradiction_q"] for s in summary])
    ax.bar(x - w / 2, evid, width=w, color=NAVY, label="Evidence quality", alpha=0.94)
    ax.bar(x + w / 2, contra, width=w, color=RUST, label="Contradiction detection", alpha=0.94)
    nice_x = {
        "single": "Single",
        "panel": "Panel",
        "council": "Council",
        "council_1round": "Council\n1 round",
        "council_no_devil": "No Devil's\nAdv.",
        "council_no_evidence": "No Evid.\nCheck",
    }
    ax.set_xticks(x)
    ax.set_xticklabels([nice_x.get(s["name"], s["name"]) for s in summary], fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Rubric score (0 to 1)", fontsize=9)
    ax.set_title("B. Evidence & contradiction checks", loc="left", fontsize=11, fontweight="bold", pad=10, color=NAVY)
    _clean(ax, axis="y")
    ax.legend(frameon=False, fontsize=8.4, loc="upper left")

    # Panel C: Accuracy vs compute cost
    ax = axes[2]
    tok = np.array([s["tokens"] for s in summary])
    jitter = {"council": 0.91, "council_no_devil": 1.10}
    tx = np.array([t * jitter.get(s["name"], 1.0) for s, t in zip(summary, tok)])
    ax.scatter(tx, acc, s=88, color=colors, zorder=3, edgecolor="white", linewidth=1.2)
    offsets = {
        "single": (9, 7),
        "panel": (9, 7),
        "council": (-56, 13),
        "council_1round": (-96, -15),
        "council_no_devil": (10, -5),
        "council_no_evidence": (9, -12),
    }
    short = {
        "single": "Single",
        "panel": "Panel",
        "council": "Council",
        "council_1round": "Council, 1 rnd",
        "council_no_devil": "No Devil's Adv.",
        "council_no_evidence": "No evid. check",
    }
    for s, xv, ty in zip(summary, tx, acc):
        dx, dy = offsets.get(s["name"], (8, 5))
        ax.annotate(
            short.get(s["name"], s["label"]),
            (xv, ty),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=8.2,
            fontweight="bold" if s["name"] == "council" else "normal",
            color=TEAL if s["name"] == "council" else INK,
        )
    ax.set_xscale("log")
    ax.set_xlim(320, 42000)
    ax.set_ylim(0.32, 0.65)
    ax.set_xlabel("Simulated tokens per query (log scale)", fontsize=9)
    ax.set_ylabel("Accuracy", fontsize=9)
    ax.set_title("C. Accuracy vs compute cost", loc="left", fontsize=11, fontweight="bold", pad=10, color=NAVY)
    _clean(ax, axis="y")

    fig.tight_layout(pad=1.6)
    fig.savefig(path, dpi=220, facecolor="#FFFFFF", bbox_inches="tight")
    plt.close(fig)


def _primary_option(demo: dict) -> tuple[str, str | None]:
    options = demo.get("options") or list(demo.get("jury", {}).get("scores", {}).keys())
    rec = demo.get("jury", {}).get("recommendation")
    if options:
        primary = rec if rec in options else options[0]
        other = next((o for o in options if o != primary), None)
        return primary, other
    return rec or "Use an existing platform", "Build a custom website"


def _option_confidence(turn: dict, primary: str, secondary: str | None) -> float:
    pos = turn.get("position")
    c = float(turn.get("confidence", 0.5))
    if pos == primary:
        return c
    if secondary and pos == secondary:
        return 1.0 - c
    if pos and pos != "Undecided":
        return 1.0 - c
    return 0.5


def opinion_series(demo: dict) -> dict:
    """Confidence toward the recommended/primary option per agent across rounds."""
    from .demo import AGENTS

    default_names = {slug: name for slug, name, _ in AGENTS if slug != "jury"}
    primary, secondary = _primary_option(demo)
    agents_in_turns = []
    for rnd in demo["rounds"]:
        for t in rnd["turns"]:
            if t["agent"] not in agents_in_turns:
                agents_in_turns.append(t["agent"])
    agents = [a for a in default_names if a in agents_in_turns] + [a for a in agents_in_turns if a not in default_names]
    names = {a: default_names.get(a, a.replace("_", " ").title()) for a in agents}

    series = {a: [] for a in agents}
    last: dict[str, dict] = {}
    support = []
    for rnd in demo["rounds"]:
        turns = {t["agent"]: t for t in rnd["turns"]}
        for a in agents:
            if a in turns:
                last[a] = turns[a]
            series[a].append(_option_confidence(last[a], primary, secondary) if a in last else np.nan)
        p = sum(1 for a in agents if last.get(a, {}).get("position") == primary)
        c = sum(1 for a in agents if last.get(a, {}).get("position") not in (None, "Undecided", primary))
        u = len(agents) - p - c
        support.append((p, c, u))
    return {
        "primary": primary,
        "secondary": secondary,
        "agents": agents,
        "names": names,
        "series": series,
        "support": support,
    }


def plot_opinion(demo: dict, path: str) -> None:
    data = opinion_series(demo)
    n_rounds = len(demo["rounds"])
    x = np.arange(n_rounds)
    xlabels = [r.get("label", f"Round {r['round_no']}") if i > 0 else "Opening" for i, r in enumerate(demo["rounds"])]
    short_labels = []
    for r in demo["rounds"]:
        if r["phase"] == "opening":
            short_labels.append("Opening")
        elif r["phase"] == "final":
            short_labels.append("Final")
        else:
            short_labels.append(f"Round {r['round_no']}")

    palette = {
        "technology_architect": NAVY,
        "financial_analyst": RUST,
        "security_expert": TEAL,
        "user_advocate": "#6D4AFF",
        "researcher": AMBER,
        "devils_advocate": SLATE,
    }

    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.0), gridspec_kw={"width_ratios": [1.35, 1]})

    ax = axes[0]
    for a in data["agents"]:
        vals = np.array(data["series"][a], dtype=float)
        lw = 2.8 if a == "technology_architect" else 1.75
        ax.plot(
            x, vals, marker="o", markersize=6, linewidth=lw,
            color=palette.get(a, SLATE),
            label=data["names"][a],
            zorder=4 if a == "technology_architect" else 2,
        )
    ax.axhline(0.5, color=INK, linewidth=0.9, linestyle=(0, (3, 3)), alpha=0.65)
    ax.text(n_rounds - 1 + 0.03, 0.506, "indifferent (0.50)", fontsize=7.8, color=SLATE, ha="right", va="bottom")
    ax.set_xticks(x)
    ax.set_xticklabels(short_labels, fontsize=9)
    ax.set_xlim(-0.14, n_rounds - 1 + 0.14)
    ax.set_ylim(0.24, 0.94)
    ax.set_ylabel(f"Confidence toward primary option", fontsize=9)
    primary_short = data["primary"] if len(data["primary"]) <= 34 else data["primary"][:31] + "…"
    ax.set_title(f"A. Confidence shift toward '{primary_short}'", loc="left", fontsize=10.5, fontweight="bold", pad=10, color=NAVY)
    _clean(ax, axis="y")
    ax.legend(frameon=False, fontsize=8.3, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=3)

    ax = axes[1]
    sup = np.array(data["support"])
    w = 0.54
    sec_label = data["secondary"] or "Alternative"
    if len(sec_label) > 22:
        sec_label = "Back custom build" if "custom" in sec_label.lower() else sec_label[:19] + "…"
    pri_label = "Back platform" if "platform" in data["primary"].lower() else (
        data["primary"] if len(data["primary"]) <= 20 else data["primary"][:17] + "…"
    )
    ax.bar(x, sup[:, 0], width=w, color=TEAL, label=pri_label)
    ax.bar(x, sup[:, 1], width=w, bottom=sup[:, 0], color=RUST, label=sec_label)
    ax.bar(x, sup[:, 2], width=w, bottom=sup[:, 0] + sup[:, 1], color="#CBD5E1", label="Undecided")
    for xi, (p, c, u) in enumerate(sup):
        ax.text(xi, p + c + u + 0.16, f"{p} / {c} / {u}", ha="center", fontsize=9, color=INK, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(short_labels, fontsize=9)
    ax.set_ylim(0, len(data["agents"]) + 1.5)
    ax.set_yticks([0, 2, 4, 6])
    ax.set_ylabel("Number of agents", fontsize=9)
    ax.set_title("B. Stated positions by round", loc="left", fontsize=10.5, fontweight="bold", pad=10, color=NAVY)
    _clean(ax, axis="y")
    ax.legend(frameon=False, fontsize=8.3, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=3)

    fig.tight_layout(pad=1.6)
    fig.savefig(path, dpi=220, facecolor="#FFFFFF", bbox_inches="tight")
    plt.close(fig)


def plot_argument_graph(demo: dict, path: str) -> None:
    """Clean layered 3-column argument graph with card nodes and zero label overlap."""
    edges = demo["graph"]["edges"]
    nodes_by_id = {n["id"]: n for n in demo["graph"]["nodes"]}

    # Clean layered positions for the canonical demo graph:
    # Left column: Devil's Advocate & Technology Architect (opening tension)
    # Center column: Claims cleanly stacked inside pill boxes
    # Right column: Pro-platform specialists & synthesis
    layout = {
        "da": (0.85, 6.25),
        "ta": (0.85, 2.35),
        "fa": (9.15, 6.65),
        "ua": (9.15, 5.15),
        "se": (9.15, 3.65),
        "res": (9.15, 1.85),
        "c_maint": (4.05, 6.65),
        "c_fees": (4.05, 5.40),
        "c_plugin": (4.05, 4.15),
        "c_flex": (4.05, 2.35),
        "c_upfront": (6.35, 6.65),
        "c_ease": (6.35, 5.15),
        "c_patch": (6.35, 3.65),
        "c_exit": (6.35, 1.85),
    }

    short_codes = {
        "da": "DA", "ta": "TA", "fa": "FA", "ua": "UA", "se": "SE", "res": "RES",
    }
    claim_text = {
        "c_flex": "Custom gives\nfull control",
        "c_maint": "Maintenance load\nis unpriced",
        "c_upfront": "Low upfront\ncost",
        "c_fees": "Fees scale &\nmigration costs",
        "c_ease": "Staff run it\nwithout devs",
        "c_plugin": "Plugin sprawl /\n3rd-party risk",
        "c_patch": "Vendor patches &\nhosted payments",
        "c_exit": "Portable data +\nreview trigger",
    }

    # Check if graph uses canonical demo IDs; otherwise compute generic 2-column layout
    use_canonical = all(nid in layout for nid in nodes_by_id)
    if not use_canonical:
        agents = [n for n in demo["graph"]["nodes"] if n["kind"] == "agent"]
        claims = [n for n in demo["graph"]["nodes"] if n["kind"] == "claim"]
        layout = {}
        for i, a in enumerate(agents):
            y = 6.5 - i * (5.0 / max(1, len(agents) - 1))
            layout[a["id"]] = (1.2, y)
            short_codes[a["id"]] = "".join(w[0] for w in a["label"].split()[:2]).upper()
        for i, c in enumerate(claims):
            y = 6.7 - i * (5.4 / max(1, len(claims) - 1))
            layout[c["id"]] = (6.0, y)
            claim_text[c["id"]] = c["label"][:32]

    edge_style = {
        "supports": dict(color=TEAL, linestyle="-", lw=1.45, alpha=0.82),
        "attacks": dict(color=RUST, linestyle=(0, (4.5, 2.5)), lw=1.5, alpha=0.85),
        "concedes": dict(color=NAVY, linestyle=(0, (1.5, 2.0)), lw=1.75, alpha=0.88),
    }

    fig, ax = plt.subplots(figsize=(12.2, 6.4))
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_xlim(-0.2, 10.4)
    ax.set_ylim(0.85, 7.65)
    ax.axis("off")

    # Subtle column headers for readability
    if use_canonical:
        header_kw = dict(fontsize=8.2, fontweight="bold", color=SLATE, ha="center", va="center")
        ax.text(0.85, 7.42, "CHALLENGER & DISSENT", **header_kw)
        ax.text(4.05, 7.42, "RISKS & TRADE-OFFS", **header_kw)
        ax.text(6.35, 7.42, "PLATFORM & EXIT CLAIMS", **header_kw)
        ax.text(9.15, 7.42, "SPECIALIST AGENTS", **header_kw)

    # Draw edges BEHIND cards
    for e in edges:
        src, dst = e["from"], e["to"]
        if src not in layout or dst not in layout:
            continue
        x1, y1 = layout[src]
        x2, y2 = layout[dst]
        st = edge_style.get(e["kind"], edge_style["supports"])

        # Anchor horizontally on card edges to avoid lines cutting through text
        sx = x1 + (0.68 if x2 > x1 else -0.68)
        ex = x2 + (-0.86 if x2 > x1 else 0.86)
        sy, ey = y1, y2

        # Bow long DA attacks cleanly overhead or between lanes
        rad = 0.08
        if src == "da" and dst in ("c_upfront", "c_ease", "c_patch"):
            rad = -0.18 if dst != "c_upfront" else -0.22
        elif src == "da" and dst == "c_flex":
            rad = 0.24
        elif src in ("fa", "ua", "se") and e["kind"] == "concedes":
            rad = 0.12
        elif src == "ta" and dst == "c_maint":
            rad = 0.16
        elif src == "ta" and dst == "c_exit":
            rad = -0.06

        arr = FancyArrowPatch(
            (sx, sy), (ex, ey),
            arrowstyle="-|>", mutation_scale=10,
            connectionstyle=f"arc3,rad={rad}",
            color=st["color"], linestyle=st["linestyle"], linewidth=st["lw"],
            alpha=st["alpha"], zorder=1,
        )
        ax.add_patch(arr)

    # Draw agent cards
    for nid, n in nodes_by_id.items():
        if nid not in layout:
            continue
        x, y = layout[nid]
        if n["kind"] == "agent":
            box = FancyBboxPatch(
                (x - 0.72, y - 0.34), 1.44, 0.68,
                boxstyle="round,pad=0.06,rounding_size=0.14",
                facecolor=NAVY, edgecolor="#0F2338", linewidth=1.2, zorder=3,
            )
            ax.add_patch(box)
            ax.text(x, y + 0.09, short_codes.get(nid, "AG"), ha="center", va="center",
                    fontsize=9.2, fontweight="bold", color="#FFFFFF", zorder=4)
            short_name = n["label"].replace("Technology ", "Tech ").replace("Financial ", "Finance ")
            ax.text(x, y - 0.16, short_name, ha="center", va="center",
                    fontsize=6.9, color="#DCE7F3", zorder=4)
        else:
            is_attack = n.get("group") == "attack"
            is_custom = n.get("group") == "custom"
            ec = RUST if is_attack else (AMBER if is_custom else TEAL)
            fc = "#FFF5F2" if is_attack else ("#FFFBEB" if is_custom else "#F0FAF7")
            box = FancyBboxPatch(
                (x - 0.86, y - 0.36), 1.72, 0.72,
                boxstyle="round,pad=0.05,rounding_size=0.12",
                facecolor=fc, edgecolor=ec, linewidth=1.55, zorder=3,
            )
            ax.add_patch(box)
            ax.text(x, y, claim_text.get(nid, n["label"]), ha="center", va="center",
                    fontsize=7.6, fontweight="normal", color=INK, zorder=4)

    handles = [
        plt.Line2D([0], [0], color=TEAL, lw=2.0, label="supports"),
        plt.Line2D([0], [0], color=RUST, lw=2.0, linestyle=(0, (4.5, 2.5)), label="attacks"),
        plt.Line2D([0], [0], color=NAVY, lw=2.2, linestyle=(0, (1.5, 2.0)), label="concedes / adopts"),
    ]
    ax.legend(handles=handles, frameon=False, loc="lower center", ncol=3, fontsize=9.2,
              bbox_to_anchor=(0.5, 0.01))
    ax.set_title("Argument graph: claim support, attacks, and concessions",
                 loc="left", fontsize=12.5, fontweight="bold", color=NAVY, x=0.02, pad=8)

    fig.tight_layout(pad=1.0)
    fig.savefig(path, dpi=220, facecolor="#FFFFFF", bbox_inches="tight")
    plt.close(fig)
