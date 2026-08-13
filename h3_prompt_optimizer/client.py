from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .media import anthropic_content_block


class APIError(RuntimeError):
    pass


@dataclass(frozen=True)
class MiniMaxConfig:
    api_key: str
    base_url: str = "https://api.minimax.io/anthropic"
    model: str = "MiniMax-M3"
    timeout: int = 300


def _contains_secret(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in ("bearer ", "api_key", "apikey", "sk-"))


class MiniMaxClient:
    def __init__(self, config: MiniMaxConfig):
        self.config = config

    def optimize(self, system_prompt: str, user_prompt: str, assets: list[Path]) -> str:
        if _contains_secret(user_prompt):
            raise APIError("创作描述中疑似包含 API Key，请移除后再生成。")
        content: list[dict] = [{"type": "text", "text": user_prompt}]
        for path in assets:
            block = anthropic_content_block(path)
            if block:
                content.append(block)
        payload = {
            "model": self.config.model,
            "max_tokens": 10000,
            "temperature": 0.3,
            "thinking": {"type": "disabled"},
            "system": system_prompt,
            "messages": [{"role": "user", "content": content}],
        }
        endpoint = self.config.base_url.rstrip("/") + "/v1/messages"
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise APIError(f"API 返回 HTTP {exc.code}：{detail[:1000]}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise APIError(f"连接 MiniMax API 失败：{exc}") from exc
        text_blocks = [item.get("text", "") for item in body.get("content", []) if item.get("type") == "text"]
        result = "\n".join(text_blocks).strip()
        if not result:
            raise APIError("API 未返回可用的文本内容。")
        return _strip_markdown_fence(result)


def _strip_markdown_fence(text: str) -> str:
    if text.startswith("```") and text.endswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            return "\n".join(lines[1:-1]).strip()
    return text
