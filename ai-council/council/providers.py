"""Common interface for hosted and local AI model providers."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


HOSTED_DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.0-flash",
    "anthropic": "claude-3-5-sonnet-latest",
    "xai": "grok-3-mini",
}


class ModelBackend:
    provider: str
    model: str

    def generate(self, system: str, user: str, json_mode: bool = True) -> str:
        raise NotImplementedError


class HostedBackend(ModelBackend):
    def __init__(self, provider: str, model: str, temperature: float = 0.3, timeout: int = 180):
        self.provider = provider
        self.model = model
        self.temperature = temperature
        self.timeout = timeout

    def generate(self, system: str, user: str, json_mode: bool = True) -> str:
        if self.provider == "openai":
            return self._openai_compatible(
                "https://api.openai.com/v1/chat/completions",
                os.environ.get("OPENAI_API_KEY"),
                system,
                user,
                json_mode,
            )
        if self.provider == "gemini":
            return self._gemini(system, user)
        if self.provider == "anthropic":
            return self._anthropic(system, user)
        if self.provider == "xai":
            return self._openai_compatible(
                "https://api.x.ai/v1/chat/completions",
                os.environ.get("XAI_API_KEY"),
                system,
                user,
                json_mode,
            )
        raise ValueError(f"Unsupported hosted provider: {self.provider}")

    def _openai_compatible(
        self,
        url: str,
        api_key: str | None,
        system: str,
        user: str,
        json_mode: bool,
    ) -> str:
        if not api_key:
            raise ConnectionError(f"{self.provider} API key is missing")
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )
        return self._read_json(req, lambda body: body["choices"][0]["message"]["content"])

    def _gemini(self, system: str, user: str) -> str:
        api_key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ConnectionError("Gemini API key is missing")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={api_key}"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": self.temperature},
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        return self._read_json(
            req,
            lambda body: body["candidates"][0]["content"]["parts"][0]["text"],
        )

    def _anthropic(self, system: str, user: str) -> str:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ConnectionError("Anthropic API key is missing")
        payload = {
            "model": self.model,
            "max_tokens": 4096,
            "temperature": self.temperature,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
        )
        return self._read_json(
            req,
            lambda body: "".join(
                block.get("text", "") for block in body.get("content", []) if block.get("type") == "text"
            ),
        )

    def _read_json(self, req: urllib.request.Request, extractor):
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            return extractor(body)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:500]
            raise RuntimeError(
                f"{self.provider} HTTP {exc.code}: {detail or exc.reason}"
            ) from exc
        except urllib.error.URLError as exc:
            raise ConnectionError(f"{self.provider} connection failed: {exc.reason}") from exc


def create_backend(
    provider: str,
    model: str | None = None,
    *,
    ollama_url: str | None = None,
    ollama_model: str | None = None,
):
    provider = provider.lower()
    if provider == "ollama":
        from .llm import DEFAULT_OLLAMA_MODEL, DEFAULT_OLLAMA_URL, OllamaBackend

        return OllamaBackend(
            model=model or ollama_model or DEFAULT_OLLAMA_MODEL,
            url=ollama_url or DEFAULT_OLLAMA_URL,
        )
    if provider not in HOSTED_DEFAULT_MODELS:
        raise ValueError(f"Unsupported AI provider: {provider}")
    return HostedBackend(provider=provider, model=model or HOSTED_DEFAULT_MODELS[provider])


def provider_status() -> dict:
    keys = {
        "openai": "OPENAI_API_KEY",
        "gemini": "GOOGLE_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "xai": "XAI_API_KEY",
    }
    return {
        provider: {
            "configured": bool(os.environ.get(env)),
            "environment_variable": env,
        }
        for provider, env in keys.items()
    }
