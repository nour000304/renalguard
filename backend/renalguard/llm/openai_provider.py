"""Optional OpenAI provider used only to phrase summaries.

Never used to fabricate values: on any error it returns the deterministic
fallback produced by the agent.
"""
from __future__ import annotations

import json
from typing import Any

import httpx

SYSTEM_PROMPT = (
    "You are a clinical documentation assistant for a CKD monitoring prototype. "
    "Rewrite the provided structured findings into a concise, neutral clinician-facing "
    "summary. Do not invent values, do not diagnose, and do not recommend treatment "
    "changes. Preserve all numbers, units, and uncertainty exactly. Keep it under 120 words."
)


class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str, model: str = "gpt-4o-mini", timeout: float = 20.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def write_summary(self, *, task: str, context: dict[str, Any], fallback: str) -> str:
        if not self.api_key:
            return fallback
        user = (
            f"Task: {task}\n"
            f"Structured findings (JSON):\n{json.dumps(context, default=str, indent=2)}\n\n"
            f"Draft summary to improve:\n{fallback}"
        )
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0.2,
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"].strip()
            return content or fallback
        except Exception:
            return fallback
