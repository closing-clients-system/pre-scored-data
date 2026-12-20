"""OpenRouter client for Closing Clients System backfill jobs."""

from __future__ import annotations

import json
import os
import time
from typing import Any

import requests

from ccs_lib import load_dotenv

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "deepseek/deepseek-v4-flash"

# Default list prices from the OpenRouter model record, in USD per token.
DEFAULT_PROMPT_PRICE = 0.00000009
DEFAULT_COMPLETION_PRICE = 0.00000018


class CostTracker:
    def __init__(self) -> None:
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.estimated_usd = 0.0
        self.reported_usd = 0.0

    def add(self, usage: dict[str, Any] | None) -> None:
        usage = usage or {}
        self.calls += 1
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        self.prompt_tokens += prompt_tokens
        self.completion_tokens += completion_tokens
        reported = usage.get("cost")
        if reported is not None:
            try:
                self.reported_usd += float(reported)
            except (TypeError, ValueError):
                pass
        self.estimated_usd += (
            prompt_tokens * DEFAULT_PROMPT_PRICE
            + completion_tokens * DEFAULT_COMPLETION_PRICE
        )

    def summary(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "estimated_usd": round(self.estimated_usd, 6),
            "reported_usd": round(self.reported_usd, 6),
        }


def get_api_key() -> str:
    load_dotenv()
    key = (os.environ.get("OPENROUTER_API_KEY") or "").strip()
    if not key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. Copy .env.example to .env and add your key."
        )
    return key


def get_model() -> str:
    load_dotenv()
    return (os.environ.get("OPENROUTER_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL


def chat_completion(
    messages: list[dict[str, str]],
    *,
    json_mode: bool = False,
    temperature: float = 0.2,
    max_tokens: int = 1800,
    retries: int = 3,
) -> tuple[str, dict[str, Any]]:
    headers = {
        "Authorization": f"Bearer {get_api_key()}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://closingclientsgroup.com",
        "X-Title": "Closing Clients System pre-scored data",
    }
    payload: dict[str, Any] = {
        "model": get_model(),
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "reasoning": {"effort": "none"},
        "reasoning_effort": "none",
        "usage": {"include": True},
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    last_error = None
    for attempt in range(1, retries + 1):
        try:
            response = requests.post(
                OPENROUTER_URL,
                headers=headers,
                data=json.dumps(payload),
                timeout=90,
            )
            if response.status_code in {429, 500, 502, 503, 504} and attempt < retries:
                time.sleep(2 * attempt)
                continue
            response.raise_for_status()
            body = response.json()
            choices = body.get("choices") or []
            if not choices:
                raise RuntimeError("OpenRouter returned no choices")
            message = choices[0].get("message") or {}
            content = message.get("content") or ""
            if isinstance(content, list):
                content = "".join(
                    part.get("text", "") if isinstance(part, dict) else str(part)
                    for part in content
                )
            usage = body.get("usage") or {}
            return str(content), usage
        except Exception as exc:  # noqa: BLE001 - retry then surface the last error
            last_error = exc
            if attempt < retries:
                time.sleep(2 * attempt)
                continue
            raise RuntimeError(f"OpenRouter request failed: {exc}") from exc
    raise RuntimeError(f"OpenRouter request failed: {last_error}")
