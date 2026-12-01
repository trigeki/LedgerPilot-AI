"""OpenAI, Anthropic and OpenAI-compatible local providers via their REST APIs.

API keys are passed only in request headers and are never logged.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.ai.providers.base import AIRequest, ProviderError, ProviderResponse

_RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}


def _post(url: str, headers: dict[str, str], body: dict[str, Any], timeout: float,
          transport: httpx.BaseTransport | None) -> dict[str, Any]:
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            resp = client.post(url, headers=headers, json=body)
    except httpx.TimeoutException as exc:
        raise ProviderError("AI provider timed out") from exc
    except httpx.HTTPError as exc:
        raise ProviderError(f"AI provider connection error: {type(exc).__name__}") from exc
    if resp.status_code >= 400:
        # Do not echo the body: it can contain request content.
        raise ProviderError(f"AI provider returned HTTP {resp.status_code}",
                            retryable=resp.status_code in _RETRYABLE_STATUS)
    try:
        return resp.json()
    except ValueError as exc:
        raise ProviderError("AI provider returned non-JSON response") from exc


class OpenAICompatibleProvider:
    """OpenAI Chat Completions with structured outputs; also used for local servers."""

    supports_images = True

    def __init__(self, *, name: str, model: str, base_url: str, api_key: str | None,
                 strict_schema: bool = True, transport: httpx.BaseTransport | None = None) -> None:
        self.name = name
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.strict_schema = strict_schema
        self._transport = transport

    def complete(self, request: AIRequest, timeout: float) -> ProviderResponse:
        user_content: Any = request.user
        if request.image_b64:
            user_content = [
                {"type": "text", "text": request.user},
                {"type": "image_url",
                 "image_url": {"url": f"data:{request.image_mime};base64,{request.image_b64}"}},
            ]
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "system", "content": request.system},
                         {"role": "user", "content": user_content}],
        }
        if self.strict_schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": request.schema_name, "strict": True, "schema": request.json_schema},
            }
        else:
            body["response_format"] = {"type": "json_object"}
            body["messages"][0]["content"] += (
                "\n\nRespond with a single JSON object matching this JSON Schema:\n"
                + json.dumps(request.json_schema)
            )
            body["temperature"] = 0
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        data = _post(f"{self.base_url}/chat/completions", headers, body, timeout, self._transport)
        try:
            message = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("unexpected response shape") from exc
        if message.get("refusal"):
            raise ProviderError("model refused the request", retryable=False)
        content = message.get("content") or ""
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ProviderError("model output was not valid JSON") from exc
        usage = data.get("usage") or {}
        return ProviderResponse(
            data=parsed,
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            tokens_estimated=not usage,
            raw_model=data.get("model"),
        )


class AnthropicProvider:
    """Anthropic Messages API; structured output enforced through a forced tool call."""

    name = "anthropic"
    supports_images = True
    api_version = "2023-06-01"

    def __init__(self, *, model: str, base_url: str, api_key: str | None,
                 transport: httpx.BaseTransport | None = None, max_tokens: int = 4096) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._transport = transport
        self.max_tokens = max_tokens

    def complete(self, request: AIRequest, timeout: float) -> ProviderResponse:
        content: list[dict[str, Any]] = []
        if request.image_b64:
            content.append({"type": "image", "source": {"type": "base64", "media_type": request.image_mime,
                                                        "data": request.image_b64}})
        content.append({"type": "text", "text": request.user})
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": request.system,
            "messages": [{"role": "user", "content": content}],
            "tools": [{"name": request.schema_name,
                       "description": "Record the structured result.",
                       "input_schema": request.json_schema}],
            "tool_choice": {"type": "tool", "name": request.schema_name},
        }
        headers = {"content-type": "application/json", "anthropic-version": self.api_version}
        if self._api_key:
            headers["x-api-key"] = self._api_key
        data = _post(f"{self.base_url}/messages", headers, body, timeout, self._transport)
        blocks = data.get("content") or []
        tool = next((b for b in blocks if b.get("type") == "tool_use" and b.get("name") == request.schema_name),
                    None)
        if tool is None or not isinstance(tool.get("input"), dict):
            raise ProviderError("model did not return the structured tool output")
        usage = data.get("usage") or {}
        return ProviderResponse(
            data=tool["input"],
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            tokens_estimated=not usage,
            raw_model=data.get("model"),
        )
