"""Live council orchestration with a real LLM backend (Ollama).

The workflow matches the demo structure in demo.py:
  opening analysis -> debate rounds -> final positions -> jury report.

Responses are validated with Pydantic; the same structure is what the
frontend and SQLite database expect.
"""

from __future__ import annotations

import json
import re
from typing import Callable, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from .demo import AGENTS
from .llm import debate_prompt, final_prompt, jury_prompt, opening_prompt
from .providers import ModelBackend, create_backend

DEBATE_AGENTS = [a[0] for a in AGENTS if a[0] != "jury"]
ROLE_NAMES = {slug: name for slug, name, _ in AGENTS}


class ClaimModel(BaseModel):
    topic: str = "general"
    text: str
    stance: Literal["supports", "attacks"] = "supports"
    evidence: Literal[
        "assumption",
        "verified",
        "partially_supported",
        "unsupported",
        "contradicted",
    ] = "assumption"


class TurnModel(BaseModel):
    position: str = "Undecided"
    confidence: float = Field(0.5, ge=0.0, le=1.0)
    statement: str
    claims: list[ClaimModel] = Field(default_factory=list)

    @field_validator("confidence", mode="before")
    @classmethod
    def _coerce_confidence(cls, v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return 0.5
        return max(0.0, min(1.0, v))


class JuryModel(BaseModel):
    recommendation: str
    headline: str = ""
    reasoning: list[str] = Field(default_factory=list)
    advantages: list[str] = Field(default_factory=list)
    disadvantages: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    dissent: str = ""
    scores: dict[str, float] = Field(default_factory=dict)

    @field_validator("reasoning", "advantages", "disadvantages", "risks", "open_questions", mode="before")
    @classmethod
    def _coerce_list(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            return [v.strip()] if v.strip() else []
        if isinstance(v, list):
            return [str(x).strip() for x in v if str(x).strip()]
        return [str(v)]

    @field_validator("scores", mode="before")
    @classmethod
    def _coerce_scores(cls, v):
        if not isinstance(v, dict):
            return {}
        out: dict[str, float] = {}
        for k, raw in v.items():
            try:
                num = float(raw)
            except (TypeError, ValueError):
                continue
            out[str(k)] = round(max(0.0, min(1.0, num)), 3)
        return out


def _extract_json(text: str) -> dict:
    """Best-effort JSON extraction from a model reply."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return json.loads(text[start:end + 1])
    raise ValueError("No JSON object found in model reply")


def _call_turn(backend, system: str, user: str, retries: int = 1) -> TurnModel:
    last_err: Exception | None = None
    prompt_user = user
    for _attempt in range(retries + 1):
        raw = backend.generate(system, prompt_user)
        try:
            return TurnModel(**_extract_json(raw))
        except (ValueError, ValidationError, json.JSONDecodeError) as err:
            last_err = err
            prompt_user = user + "\nReturn a single valid JSON object matching the requested keys, nothing else."
    raise ValueError(f"Agent response failed validation: {last_err}")


def _call_jury(backend, question: str, options: list[str], transcript: str, retries: int = 1) -> JuryModel:
    system, user = jury_prompt(question, options, transcript)
    prompt_user = user
    raw = ""
    for _attempt in range(retries + 1):
        raw = backend.generate(system, prompt_user)
        try:
            data = _extract_json(raw)
            data.setdefault("recommendation", options[0])
            data.setdefault("headline", f"Recommended option: {data['recommendation']}")
            model = JuryModel(**data)
            if not model.scores and options:
                model.scores = {
                    opt: (0.75 if opt == model.recommendation else 0.45)
                    for opt in options
                }
            return model
        except (ValueError, ValidationError, json.JSONDecodeError):
            prompt_user = user + "\nReturn a single valid JSON object with the exact requested keys, nothing else."

    fallback_scores = {opt: (0.65 if i == 0 else 0.45) for i, opt in enumerate(options)}
    return JuryModel(
        recommendation=options[0],
        headline=f"Recommended option: {options[0]}",
        reasoning=[raw[:400]] if raw else ["Jury output could not be parsed as structured JSON."],
        scores=fallback_scores,
    )


def _transcript(rounds: list[dict], agent_names: dict[str, str] | None = None) -> str:
    names = {**ROLE_NAMES, **(agent_names or {})}
    lines = []
    for rnd in rounds:
        lines.append(f"--- Round {rnd['round_no']}: {rnd['label']} ---")
        for t in rnd["turns"]:
            claims = "; ".join(f"[{c['stance']}/{c['evidence']}] {c['text']}" for c in t.get("claims", []))
            lines.append(
                f"{names.get(t['agent'], t['agent'])} (position: {t.get('position')}, "
                f"confidence {t.get('confidence', 0.5):.2f}): {t['statement']} {claims}".strip()
            )
    return "\n".join(lines)


def build_graph(rounds: list[dict], selected_agents: list[str] | None = None) -> dict:
    """Derive an argument graph from structured turns (claims are deduplicated)."""
    nodes, edges, seen = [], [], {}
    agent_slugs = selected_agents or DEBATE_AGENTS
    for slug in agent_slugs:
        nodes.append({"id": slug, "label": ROLE_NAMES.get(slug, slug.replace("_", " ").title()), "kind": "agent", "group": "neutral"})
    for rnd in rounds:
        if rnd["phase"] == "final":
            continue
        for t in rnd["turns"]:
            for c in t.get("claims", []):
                key = c["text"].strip()
                if not key:
                    continue
                if key not in seen:
                    cid = f"c{len(seen) + 1}"
                    seen[key] = cid
                    nodes.append({
                        "id": cid,
                        "label": c["text"][:64],
                        "topic": c.get("topic", "general"),
                        "evidence": c.get("evidence", "assumption"),
                        "kind": "claim",
                        "group": "attack" if c.get("stance") == "attacks" else "platform",
                    })
                edges.append({"from": t["agent"], "to": seen[key], "kind": c.get("stance", "supports")})
    return {"nodes": nodes, "edges": edges}


def run_council(
    question: str,
    options: list[str],
    context: str,
    backend,
    rounds: int = 2,
    progress_callback: Callable[[str], None] | None = None,
    selected_agents: list[str] | None = None,
    agent_specs: dict[str, dict] | None = None,
    backend_factory: Callable[[str, str | None], ModelBackend] | None = None,
) -> dict:
    """Run a full live debate and return a debate dict in the demo.py format."""
    result_rounds: list[dict] = []
    specs = agent_specs or {}
    debate_agents = [
        slug
        for slug in (selected_agents or DEBATE_AGENTS)
        if (slug in ROLE_NAMES or slug in specs) and slug != "jury"
    ]
    if not debate_agents:
        raise ValueError("Select at least one council agent.")
    default_model = getattr(backend, "model", None)

    def _backend_for_agent(slug: str):
        spec = specs.get(slug, {})
        provider = str(spec.get("provider") or "ollama").lower()
        model = spec.get("model")
        if provider == "ollama":
            if model and hasattr(backend, "model"):
                backend.model = str(model)
            elif default_model and hasattr(backend, "model"):
                backend.model = str(default_model)
            return backend
        if backend_factory is None:
            return create_backend(provider, str(model) if model else None)
        return backend_factory(provider, str(model) if model else None)
    agent_names = {
        slug: (specs[slug].get("name") if slug in specs else ROLE_NAMES.get(slug, slug))
        for slug in debate_agents
    }

    def _notify(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    # Round 0: independent opening
    _notify("Running Round 0: independent opening analysis")
    opening = {"round_no": 0, "phase": "opening", "label": "Independent analysis", "turns": []}
    for slug in debate_agents:
        spec = specs.get(slug, {})
        agent_backend = _backend_for_agent(slug)
        system, user = opening_prompt(
            slug,
            question,
            options,
            context,
            role_name=spec.get("name"),
            role_prompt=spec.get("role_prompt"),
        )
        turn = _call_turn(agent_backend, system, user)
        opening["turns"].append({"agent": slug, **turn.model_dump()})
        _notify(
            f"{agent_names.get(slug, slug)} — opening: "
            f"{turn.position} (confidence {turn.confidence:.0%}). {turn.statement}"
        )
    result_rounds.append(opening)

    # Debate rounds
    for r in range(1, rounds + 1):
        _notify(f"Running Round {r}: challenge and response")
        transcript = _transcript(result_rounds, agent_names)
        rnd = {"round_no": r, "phase": "debate", "label": f"Challenge and response {r}", "turns": []}
        for slug in debate_agents:
            spec = specs.get(slug, {})
            agent_backend = _backend_for_agent(slug)
            system, user = debate_prompt(
                slug,
                question,
                options,
                transcript,
                role_name=spec.get("name"),
                role_prompt=spec.get("role_prompt"),
            )
            turn = _call_turn(agent_backend, system, user)
            rnd["turns"].append({"agent": slug, **turn.model_dump()})
            _notify(
                f"{agent_names.get(slug, slug)} — round {r}: "
                f"{turn.position} (confidence {turn.confidence:.0%}). {turn.statement}"
            )
        result_rounds.append(rnd)

    # Final positions
    _notify("Collecting final positions")
    transcript = _transcript(result_rounds, agent_names)
    final = {"round_no": rounds + 1, "phase": "final", "label": "Final positions", "turns": []}
    for slug in debate_agents:
        spec = specs.get(slug, {})
        agent_backend = _backend_for_agent(slug)
        system, user = final_prompt(
            slug,
            question,
            options,
            transcript,
            role_name=spec.get("name"),
            role_prompt=spec.get("role_prompt"),
        )
        turn = _call_turn(agent_backend, system, user)
        final["turns"].append({"agent": slug, **turn.model_dump()})
        _notify(
            f"{agent_names.get(slug, slug)} — final: "
            f"{turn.position} (confidence {turn.confidence:.0%}). {turn.statement}"
        )
    result_rounds.append(final)

    _notify("Synthesizing Jury report")
    jury_backend = _backend_for_agent("jury")
    jury = _call_jury(jury_backend, question, options, _transcript(result_rounds, agent_names))

    return {
        "question": question,
        "context": context,
        "options": options,
        "rounds": result_rounds,
        "jury": jury.model_dump(),
        "graph": build_graph(result_rounds, debate_agents),
    }
