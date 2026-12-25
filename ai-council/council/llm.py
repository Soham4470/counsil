"""Ollama client, health probe, and prompt templates for live council runs.

On a machine with Ollama running (`ollama serve`, then `ollama pull llama3.2:3b`):

    from council.llm import OllamaBackend, check_ollama_status
    print(check_ollama_status())
    backend = OllamaBackend("llama3.2:3b")
    text = backend.generate(*opening_prompt("financial_analyst", question, options))
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .demo import AGENTS

DEFAULT_OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
DEFAULT_OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2:3b")

ROLE_PROMPTS = {slug: prompt for slug, _name, prompt in AGENTS}
ROLE_NAMES = {slug: name for slug, name, _prompt in AGENTS}

SCHEMA_HINT = (
    'Return JSON only, with keys: "position" (one of the options, or "Undecided"), '
    '"confidence" (0 to 1), "statement" (2 to 4 sentences), '
    '"claims" (list of {"topic", "text", "stance": "supports"|"attacks", '
    '"evidence": "assumption"|"verified"|"partially_supported"|"unsupported"|"contradicted"}).'
)


def check_ollama_status(url: str | None = None, timeout: float = 0.8) -> dict:
    """Probe a local Ollama server and return availability and installed models."""
    target = (url or DEFAULT_OLLAMA_URL).rstrip("/")
    req = urllib.request.Request(f"{target}/api/tags", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        models = [m.get("name") for m in body.get("models", []) if m.get("name")]
        return {
            "available": True,
            "url": target,
            "models": models,
            "error": None,
        }
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {
            "available": False,
            "url": target,
            "models": [],
            "error": str(exc),
        }


class OllamaBackend:
    def __init__(
        self,
        model: str = DEFAULT_OLLAMA_MODEL,
        url: str = DEFAULT_OLLAMA_URL,
        temperature: float = 0.4,
        timeout: int = 180,
    ):
        self.model = model
        self.url = url.rstrip("/")
        self.temperature = temperature
        self.timeout = timeout

    def generate(self, system: str, user: str, json_mode: bool = True) -> str:
        payload: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {"temperature": self.temperature},
        }
        if json_mode:
            payload["format"] = "json"
        req = urllib.request.Request(
            f"{self.url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:300]
            raise RuntimeError(f"Ollama HTTP {exc.code} for model '{self.model}': {detail or exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise ConnectionError(f"Cannot reach Ollama at {self.url}: {exc.reason}") from exc
        return body["message"]["content"]


def opening_prompt(
    agent: str,
    question: str,
    options: list[str],
    context: str = "",
    role_name: str | None = None,
    role_prompt: str | None = None,
) -> tuple[str, str]:
    name = role_name or ROLE_NAMES[agent]
    prompt = role_prompt or ROLE_PROMPTS[agent]
    system = (
        f"You are the {name} on a decision council. {prompt} "
        f"Analyse independently before seeing other agents' views. {SCHEMA_HINT}"
    )
    user = f"Question: {question}\nOptions: {options}\nContext: {context or 'None provided.'}\nGive your independent analysis."
    return system, user


def debate_prompt(
    agent: str,
    question: str,
    options: list[str],
    transcript: str,
    role_name: str | None = None,
    role_prompt: str | None = None,
) -> tuple[str, str]:
    name = role_name or ROLE_NAMES[agent]
    prompt = role_prompt or ROLE_PROMPTS[agent]
    system = (
        f"You are the {name} on a decision council. {prompt} "
        f"Read the other agents' arguments. Challenge weak points where you disagree, concede where "
        f"you were wrong, and update your confidence. {SCHEMA_HINT}"
    )
    user = f"Question: {question}\nOptions: {options}\nTranscript so far:\n{transcript}\nRespond."
    return system, user


def final_prompt(
    agent: str,
    question: str,
    options: list[str],
    transcript: str,
    role_name: str | None = None,
    role_prompt: str | None = None,
) -> tuple[str, str]:
    name = role_name or ROLE_NAMES[agent]
    prompt = role_prompt or ROLE_PROMPTS[agent]
    system = (
        f"You are the {name} on a decision council. {prompt} "
        f"After reading the full debate, restate your final position concisely and update your confidence. "
        f"{SCHEMA_HINT}"
    )
    user = f"Question: {question}\nOptions: {options}\nTranscript so far:\n{transcript}\nState your final position."
    return system, user


def jury_prompt(question: str, options: list[str], transcript: str) -> tuple[str, str]:
    system = (
        "You are the Jury / Chairperson of a decision council. Weigh the quality of reasoning and "
        "the evidence status of each claim, not the number of agents on each side. Return JSON only with "
        '"recommendation" (one of the options), "headline", "scores" (object mapping each option to a 0..1 score), '
        '"reasoning" (list), "advantages" (list), "disadvantages" (list), "risks" (list), '
        '"open_questions" (list), "dissent".'
    )
    user = f"Question: {question}\nOptions: {options}\nFull transcript:\n{transcript}\nWrite the final report."
    return system, user
