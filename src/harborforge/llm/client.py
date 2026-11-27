"""Unified multi-provider LLM client (Gemini, xAI Grok, OpenRouter, OpenAI, Anthropic, Claude CLI)."""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """Raised when an LLM request fails or returns unparseable output."""


@dataclass
class LLMConfig:
    """Configuration selecting LLM provider, model, and transport."""

    provider: str = "auto"  # auto | groq | gemini | xai | grok | openrouter | openai | anthropic | claude-cli
    model: str | None = None
    temperature: float = 0.2
    max_tokens: int = 8192
    timeout_sec: float = 45.0
    allow_fallback: bool = True


def _claude_openrouter_token() -> str:
    """Return local OpenRouter token from ~/.claude/settings.json if configured there."""
    cfg_path = pathlib.Path.home() / ".claude" / "settings.json"
    if not cfg_path.is_file():
        return ""
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    env = data.get("env") or {}
    base = str(env.get("ANTHROPIC_BASE_URL", ""))
    if "openrouter.ai" in base:
        return str(env.get("ANTHROPIC_AUTH_TOKEN", "")).strip()
    return ""


class LLMClient:
    """Clean multi-provider LLM adapter with structured JSON schema extraction."""

    def __init__(self, config: LLMConfig | None = None) -> None:
        self.config = config or LLMConfig()
        self.provider, self.model, self.api_key = self._resolve_provider()
        self._last_call_at = 0.0

    def _resolve_provider(self) -> tuple[str, str, str]:
        req = self.config.provider.lower()
        if req == "grok":
            req = "xai"

        env_map: list[tuple[str, str, str]] = [
            ("gemini", "GEMINI_API_KEY", self.config.model or "gemini-3.8-flash"),
            ("gemini", "GOOGLE_API_KEY", self.config.model or "gemini-3.8-flash"),
            ("groq", "GROQ_API_KEY", self.config.model or "openai/gpt-oss-120b"),
            ("xai", "XAI_API_KEY", self.config.model or "grok-4.3"),
            ("xai", "GROK_API_KEY", self.config.model or "grok-4.3"),
            ("openrouter", "OPENROUTER_API_KEY", self.config.model or "google/gemini-2.5-flash"),
            ("openai", "OPENAI_API_KEY", self.config.model or "gpt-4o-mini"),
            ("anthropic", "ANTHROPIC_API_KEY", self.config.model or "claude-sonnet-4-20250514"),
        ]

        if req != "auto":
            if req == "claude-cli":
                if not shutil.which("claude"):
                    raise LLMError("claude CLI is not installed on PATH.")
                return "claude-cli", self.config.model or "sonnet", ""
            for prov, env_name, default_model in env_map:
                if prov == req:
                    val = os.environ.get(env_name, "").strip()
                    if val:
                        return prov, default_model, val
            if req == "openrouter":
                tok = _claude_openrouter_token()
                if tok:
                    return "openrouter", self.config.model or "google/gemini-2.5-flash", tok
            raise LLMError(f"Requested provider '{req}' has no API key set in environment.")

        for prov, env_name, default_model in env_map:
            val = os.environ.get(env_name, "").strip()
            if val:
                return prov, default_model, val

        tok = _claude_openrouter_token()
        if tok:
            return "openrouter", self.config.model or "google/gemini-2.5-flash", tok

        if shutil.which("claude"):
            return "claude-cli", self.config.model or "sonnet", ""

        raise LLMError(
            "No LLM API key found. Set GEMINI_API_KEY, XAI_API_KEY, OPENROUTER_API_KEY, "
            "OPENAI_API_KEY, or ANTHROPIC_API_KEY."
        )

    def complete(self, system_prompt: str, user_prompt: str, *, json_mode: bool = False) -> str:
        """Send a chat completion request to the resolved provider and return text."""
        if self.provider == "gemini":
            return self._call_gemini(system_prompt, user_prompt, json_mode=json_mode)
        if self.provider in ("groq", "xai", "openrouter", "openai"):
            base_urls = {
                "groq": "https://api.groq.com/openai/v1/chat/completions",
                "xai": "https://api.x.ai/v1/chat/completions",
                "openrouter": "https://openrouter.ai/api/v1/chat/completions",
                "openai": "https://api.openai.com/v1/chat/completions",
            }
            return self._call_openai_compat(
                base_urls[self.provider],
                system_prompt,
                user_prompt,
                json_mode=json_mode,
            )
        if self.provider == "anthropic":
            return self._call_anthropic(system_prompt, user_prompt)
        if self.provider == "claude-cli":
            return self._call_claude_cli(system_prompt, user_prompt)
        raise LLMError(f"Unsupported provider: {self.provider}")

    def complete_json(self, system_prompt: str, user_prompt: str, schema_cls: type[T]) -> T:
        """Request JSON output conforming to *schema_cls*, retrying once on parse errors."""
        schema_json = json.dumps(schema_cls.model_json_schema(), indent=2)
        augmented_sys = (
            f"{system_prompt}\n\n"
            "Return ONLY valid JSON matching this JSON Schema (no markdown fences, no commentary):\n"
            f"{schema_json}"
        )
        last_err: Exception | None = None
        prompt = user_prompt
        for _ in range(3):
            raw = self.complete(augmented_sys, prompt, json_mode=True)
            cleaned = _extract_json_block(raw)
            try:
                return schema_cls.model_validate_json(cleaned)
            except (ValidationError, ValueError) as exc:
                last_err = exc
                trunc_hint = (
                    " (Previous output was cut off — emit much SHORTER surgical `search`/`replace` hunks, 3-15 lines each, never whole files.)"
                    if "EOF" in str(exc)
                    else ""
                )
                prompt = (
                    f"{user_prompt}\n\nPrevious response failed JSON validation with:\n{exc}{trunc_hint}\n"
                    "Return ONLY strictly valid JSON."
                )
        raise LLMError(f"Failed to parse structured JSON after 3 attempts: {last_err}")

    def _post_with_retry(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        payload: dict,
        max_attempts: int = 4,
    ) -> dict:
        if self.provider == "groq":
            elapsed = time.monotonic() - self._last_call_at
            if elapsed < 10.0 and self._last_call_at > 0:
                time.sleep(10.0 - elapsed)
        with httpx.Client(timeout=self.config.timeout_sec) as client:
            for attempt in range(max_attempts):
                self._last_call_at = time.monotonic()
                try:
                    resp = client.post(url, headers=headers or {}, json=payload)
                except httpx.HTTPError as exc:
                    if attempt + 1 < max_attempts:
                        time.sleep(3 * (attempt + 1))
                        continue
                    raise LLMError(f"{self.provider} request timeout/network error: {exc}") from exc

                is_daily_quota = resp.status_code == 429 and any(
                    k in resp.text for k in ("limit:", "exceeded your current quota", "PerDay")
                )
                if resp.status_code in (429, 502, 503) and not is_daily_quota and attempt + 1 < max_attempts:
                    retry_after = resp.headers.get("retry-after")
                    wait_s = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() else (4 * (attempt + 1))
                    time.sleep(min(wait_s, 65.0))
                    continue
                if resp.status_code >= 400:
                    raise LLMError(
                        f"{self.provider} API error ({resp.status_code}): {resp.text[:400]}"
                    )
                return resp.json()
        raise LLMError(f"{self.provider} API failed after retries")

    def _call_gemini(self, system_prompt: str, user_prompt: str, *, json_mode: bool = False) -> str:
        candidates = [self.model]
        if self.config.allow_fallback:
            for peer in (
                "gemini-3.1-flash-lite",
                "gemini-3.5-flash-lite",
                "gemini-flash-lite-latest",
                "gemini-3.6-flash",
                "gemini-3-flash-preview",
                "gemini-3.8-flash",
                "gemini-3.7-flash",
                "gemini-2.5-flash",
            ):
                if peer not in candidates:
                    candidates.append(peer)

        last_err: LLMError | None = None
        for mod in candidates:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{mod}:generateContent?key={self.api_key}"
            )
            gen_cfg: dict[str, object] = {
                "temperature": self.config.temperature,
                "maxOutputTokens": max(self.config.max_tokens, 32768),
            }
            if "2.5" in mod:
                gen_cfg["thinkingConfig"] = {"thinkingBudget": 2048}
            elif mod == "gemini-3-flash-preview":
                gen_cfg["thinkingConfig"] = {"thinkingLevel": "LOW"}
            if json_mode:
                gen_cfg["responseMimeType"] = "application/json"
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": gen_cfg,
            }
            try:
                data = self._post_with_retry(url, payload=payload)
                parts = data["candidates"][0]["content"]["parts"]
                self.model = mod
                return "".join(p.get("text", "") for p in parts).strip()
            except LLMError as exc:
                last_err = exc
                msg = str(exc).lower()
                is_quota_or_transient = any(
                    k in msg for k in ("429", "404", "503", "quota", "not found", "high demand", "timeout", "timed out")
                )
                if self.config.allow_fallback and is_quota_or_transient and mod != candidates[-1]:
                    continue
                if (
                    self.config.allow_fallback
                    and self.config.provider == "auto"
                    and is_quota_or_transient
                    and len(user_prompt) <= 28_000
                ):
                    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
                    if groq_key:
                        orig = (self.provider, self.model, self.api_key)
                        try:
                            self.provider, self.model, self.api_key = (
                                "groq",
                                "openai/gpt-oss-120b",
                                groq_key,
                            )
                            return self._call_openai_compat(
                                "https://api.groq.com/openai/v1/chat/completions",
                                system_prompt,
                                user_prompt,
                                json_mode=json_mode,
                            )
                        finally:
                            self.provider, self.model, self.api_key = orig
                raise
            except (KeyError, IndexError) as exc:
                raise LLMError(f"Unexpected Gemini response shape: {data}") from exc
        raise LLMError(str(last_err))

    def _call_openai_compat(
        self,
        url: str,
        system_prompt: str,
        user_prompt: str,
        *,
        json_mode: bool = False,
    ) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        fallback_models = [self.model]
        if self.provider == "groq" and self.config.allow_fallback:
            for cand in ("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"):
                if cand not in fallback_models:
                    fallback_models.append(cand)
        if self.provider == "openrouter" and self.model.endswith(":free"):
            for cand in [
                "google/gemma-4-26b-a4b-it:free",
                "recursive/flint-v1.0:free",
                "nvidia/nemotron-3-ultra-550b-a55b:free",
                "nvidia/nemotron-3.5-super-vl:free",
            ]:
                if cand not in fallback_models:
                    fallback_models.append(cand)

        last_err: Exception | None = None
        for model_id in fallback_models:
            max_tok = 16384 if model_id.endswith(":free") else (
                min(self.config.max_tokens, 3400) if self.provider == "groq" else self.config.max_tokens
            )
            payload: dict[str, object] = {
                "model": model_id,
                "temperature": self.config.temperature,
                "max_tokens": max_tok,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            if json_mode and self.provider == "openai":
                payload["response_format"] = {"type": "json_object"}
            try:
                data = self._post_with_retry(url, headers=headers, payload=payload)
                msg = data["choices"][0]["message"]
                text = msg.get("content") or msg.get("reasoning") or ""
                if not text.strip():
                    raise LLMError(f"Empty response from {self.provider}/{model_id}: {data}")
                return text.strip()
            except LLMError as exc:
                last_err = exc
                if ("429" in str(exc) or "413" in str(exc)) and model_id != fallback_models[-1]:
                    continue
                raise
            except (KeyError, IndexError, TypeError) as exc:
                raise LLMError(f"Unexpected {self.provider} response shape: {data}") from exc
        raise LLMError(str(last_err))

    def _call_anthropic(self, system_prompt: str, user_prompt: str) -> str:
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": self.model,
            "max_tokens": 8192,
            "temperature": self.config.temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        data = self._post_with_retry(
            "https://api.anthropic.com/v1/messages", headers=headers, payload=payload
        )
        return "".join(b.get("text", "") for b in data.get("content", [])).strip()

    def _call_claude_cli(self, system_prompt: str, user_prompt: str) -> str:
        combined = f"SYSTEM:\n{system_prompt}\n\nUSER:\n{user_prompt}"
        cmd = ["claude", "--model", self.model, "-p", combined, "--output-format", "text"]
        proc = subprocess.run(
            cmd,
            input="",
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=int(self.config.timeout_sec),
        )
        if proc.returncode != 0:
            raise LLMError(f"claude CLI failed: {(proc.stderr or proc.stdout).strip()}")
        return proc.stdout.strip()


def _extract_json_block(raw: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    fence = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, flags=re.DOTALL)
    if fence:
        return fence.group(1).strip()

    decoder = json.JSONDecoder()
    best_span: tuple[int, int] | None = None
    for idx, ch in enumerate(text):
        if ch in "{[":
            try:
                _, end_idx = decoder.raw_decode(text, idx)
                if best_span is None or (end_idx - idx) > (best_span[1] - best_span[0]):
                    best_span = (idx, end_idx)
            except json.JSONDecodeError:
                continue
    if best_span is not None:
        return text[best_span[0] : best_span[1]]

    start = min((i for i in (text.find("{"), text.find("[")) if i != -1), default=-1)
    end = max(text.rfind("}"), text.rfind("]"))
    if start != -1 and end > start:
        return text[start : end + 1]
    return text
