from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .media import data_url, media_label
from .modes import media_kind


class APIError(RuntimeError):
    pass


FASTAPI_PROVIDER = "自定义 FastAPI（OpenAI 兼容）"
PROVIDERS = (FASTAPI_PROVIDER,)


def validate_api_key(value: str) -> str:
    key = value.strip()
    if not key:
        return ""
    if "\r" in key or "\n" in key:
        raise APIError("API Key 中包含换行。请只填写纯 API Key，不要填写 cd、python 等启动命令。")
    if re.match(r"^bearer\s+", key, re.IGNORECASE):
        raise APIError("API Key 不需要添加 Bearer 前缀，请只粘贴 Key 本身。")
    if re.match(r"^(?:cd\s|python(?:3)?\s|py\s|set\s|export\s|\$env:)", key, re.IGNORECASE):
        raise APIError("API Key 输入错误：不要填写 cd、python 等启动命令，请只粘贴 API Key。")
    if any(ord(character) < 32 or ord(character) == 127 for character in key):
        raise APIError("API Key 中包含不可见控制字符，请重新粘贴纯 API Key。")
    return key


@dataclass(frozen=True)
class ProviderConfig:
    provider: str
    api_key: str
    base_url: str = ""
    model: str = ""
    timeout: int = 300

    @property
    def resolved_key(self) -> str:
        return validate_api_key(self.api_key or os.environ.get("OPENAI_API_KEY", ""))

    @property
    def endpoint(self) -> str:
        base = self.base_url.strip() or os.environ.get("OPENAI_BASE_URL", "").strip()
        if not re.match(r"^https?://", base):
            raise APIError("FastAPI Base URL 必须以 http:// 或 https:// 开头。")
        base = base.rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"

    @property
    def resolved_model(self) -> str:
        if not self.model.strip():
            raise APIError("自定义 FastAPI 接口需要填写视觉模型 ID。")
        return self.model.strip()


def _contains_secret(text: str) -> bool:
    return bool(re.search(r"\bsk-[A-Za-z0-9_-]{16,}\b|bearer\s+|api[_ -]?key", text, re.IGNORECASE))


class PromptLLMClient:
    def __init__(self, config: ProviderConfig):
        self.config = config

    def optimize(self, system_prompt: str, user_prompt: str, assets: list[Path], label_style: str) -> str:
        if _contains_secret(user_prompt):
            raise APIError("创作描述中疑似包含 API Key，请移除后再生成。")
        key = self.config.resolved_key
        if not key:
            raise APIError("当前提示词模型供应商缺少 API Key。")
        parts = self._content_parts(key, user_prompt, assets, label_style)
        payload = {
            "model": self.config.resolved_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": parts if len(parts) > 1 else user_prompt},
            ],
            "temperature": 0.3,
            "stream": False,
        }
        body = self._json_request(self.config.endpoint, key, payload)
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise APIError("提示词模型响应缺少 choices[0].message.content。") from exc
        if isinstance(content, list):
            content = "".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
        if not isinstance(content, str) or not content.strip():
            raise APIError("提示词模型未返回可用文本。")
        return _strip_markdown_fence(content.strip())

    def test_connection(self) -> str:
        """Verify endpoint, credentials, model and basic image multimodal support."""
        key = self.config.resolved_key
        if not key:
            raise APIError("连通测试需要填写 API Key。")
        transparent_pixel = (
            "data:image/png;base64,"
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUB"
            "AScY42YAAAAASUVORK5CYII="
        )
        payload = {
            "model": self.config.resolved_model,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": "Inspect the attached image and reply only: OK"},
                {"type": "image_url", "image_url": {"url": transparent_pixel}},
            ]}],
            "temperature": 0,
            "max_tokens": 16,
            "stream": False,
        }
        body = self._json_request(self.config.endpoint, key, payload)
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise APIError("接口已响应，但返回格式不兼容：缺少 choices[0].message.content。") from exc
        if isinstance(content, list):
            content = "".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
        if not isinstance(content, str) or not content.strip():
            raise APIError("接口已响应，但模型没有返回有效文本。")
        return content.strip()

    def _content_parts(self, key: str, user_prompt: str, assets: list[Path], label_style: str) -> list[dict]:
        parts: list[dict] = [{"type": "text", "text": user_prompt}]
        counters = {"image": 0, "video": 0}
        for path in assets:
            kind = media_kind(path)
            counters[kind] += 1
            label = media_label(kind, counters[kind], label_style)
            parts.append({"type": "text", "text": f"The next attached {kind} is {label}. Analyze its complete content."})
            block_type = "image_url" if kind == "image" else "video_url"
            parts.append({"type": block_type, block_type: {"url": data_url(path)}})
        return parts

    def _json_request(self, endpoint: str, key: str, payload: dict) -> dict:
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            method="POST",
        )
        return self._open(request)

    def _open(self, request: urllib.request.Request) -> dict:
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise APIError(f"提示词模型返回 HTTP {exc.code}：{detail[:1000]}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise APIError(f"连接提示词模型失败：{exc}") from exc


def _strip_markdown_fence(text: str) -> str:
    if text.startswith("```") and text.endswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            return "\n".join(lines[1:-1]).strip()
    return text
