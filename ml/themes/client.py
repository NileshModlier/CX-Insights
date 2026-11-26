"""Call an OpenAI-compatible chat model at temperature 0 with the theme schema."""

from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Callable

from ml.themes.schema import THEME_JSON_SCHEMA

Transport = Callable[[str, dict, dict], str]


class LlmClient:
    def __init__(self, transport: Transport, model: str, api_key: str, url: str) -> None:
        self.transport = transport
        self.model = model
        self.api_key = api_key
        self.url = url

    def complete(self, prompt: str, comment: str) -> str:
        body = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": comment},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "comment_theme",
                    "strict": True,
                    "schema": THEME_JSON_SCHEMA,
                },
            },
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        raw = self.transport(self.url, body, headers)
        payload = json.loads(raw)
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("theme model response did not contain message content") from exc
        if not isinstance(content, str):
            raise RuntimeError("theme model content was not a string")
        return content


def urllib_transport(url: str, body: dict, headers: dict) -> str:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def client_from_env(transport: Transport = urllib_transport) -> LlmClient:
    api_key = os.environ.get("CX_LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Set CX_LLM_API_KEY or OPENAI_API_KEY before classifying comments.")
    return LlmClient(
        transport=transport,
        model=os.environ.get("CX_LLM_MODEL", "gpt-4o-mini"),
        api_key=api_key,
        url=os.environ.get("CX_LLM_BASE_URL", "https://api.openai.com/v1/chat/completions"),
    )
