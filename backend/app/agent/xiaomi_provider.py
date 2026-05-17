from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Dict

from .provider_base import AgentProvider, ProviderCallError, ProviderConfigError, ProviderContext


class XiaomiProvider(AgentProvider):
    name = "xiaomi"

    def __init__(self, *, api_key: str, base_url: str, model: str) -> None:
        if not api_key:
            raise ProviderConfigError("XIAOMI_API_KEY is required")
        if not base_url:
            raise ProviderConfigError("XIAOMI_BASE_URL is required")
        if not model:
            raise ProviderConfigError("XIAOMI_MODEL is required")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    def generate_json(self, prompt: str, ctx: ProviderContext) -> str:
        endpoint = f"{self.base_url}/chat/completions"
        body = {
            "model": self.model,
            "temperature": ctx.temperature,
            "messages": [
                {"role": "system", "content": "你是电费诊断助手，只输出 JSON，不做电费重算。"},
                {"role": "user", "content": prompt},
            ],
        }
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                text = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raise ProviderCallError(f"xiaomi http error: {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise ProviderCallError(f"xiaomi network error: {exc.reason}") from exc
        except Exception as exc:
            raise ProviderCallError(f"xiaomi call failed: {exc}") from exc
        return _extract_content(text)


def _extract_content(raw: str) -> str:
    try:
        data: Dict[str, object] = json.loads(raw)
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ValueError("choices missing")
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        if not isinstance(message, dict):
            raise ValueError("message missing")
        content = message.get("content")
        if not isinstance(content, str):
            raise ValueError("content missing")
        return content
    except Exception as exc:
        raise ProviderCallError(f"xiaomi response parse error: {exc}") from exc
