from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


class ProviderError(Exception):
    """Transport, HTTP, refusal or parsing failure from an AI provider."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass
class AIRequest:
    task: str  # "extract_document" | "categorize"
    system: str
    user: str
    schema_name: str
    json_schema: dict
    image_b64: str | None = None
    image_mime: str | None = None
    # Structured copy of the inputs. ONLY the mock provider reads this; real
    # providers see exactly the same information through `system`/`user`.
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderResponse:
    data: dict[str, Any]
    input_tokens: int
    output_tokens: int
    tokens_estimated: bool = False
    raw_model: str | None = None


class AIProvider(Protocol):
    name: str
    model: str
    supports_images: bool

    def complete(self, request: AIRequest, timeout: float) -> ProviderResponse: ...
