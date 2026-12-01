"""AI orchestration: provider selection, retries, schema validation and metering.

Callers receive an `AIOutcome`. On any failure `result` is None and `error`
explains why. Callers must then route the item to human review; nothing is
ever auto-approved without a validated result.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.ai.prompts import PROMPT_VERSION, categorization_messages, extraction_messages
from app.ai.providers.base import AIProvider, AIRequest, ProviderError
from app.ai.providers.http_providers import AnthropicProvider, OpenAICompatibleProvider
from app.ai.providers.mock import MockProvider
from app.ai.schemas import (
    CATEGORIZATION_JSON_SCHEMA,
    EXTRACTION_JSON_SCHEMA,
    CategorizationBatch,
    DocumentExtraction,
)
from app.config import Settings, get_settings
from app.models import AIUsage

T = TypeVar("T", bound=BaseModel)


class ProviderConfigError(RuntimeError):
    pass


def build_provider(settings: Settings) -> AIProvider:
    p = settings.ai_provider
    if p == "mock":
        return MockProvider()
    if p == "openai":
        if not settings.openai_api_key or not settings.openai_api_key.get_secret_value():
            raise ProviderConfigError("AI_PROVIDER=openai but OPENAI_API_KEY is not set")
        return OpenAICompatibleProvider(name="openai", model=settings.openai_model,
                                        base_url=settings.openai_base_url,
                                        api_key=settings.openai_api_key.get_secret_value())
    if p == "anthropic":
        if not settings.anthropic_api_key or not settings.anthropic_api_key.get_secret_value():
            raise ProviderConfigError("AI_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set")
        return AnthropicProvider(model=settings.anthropic_model, base_url=settings.anthropic_base_url,
                                 api_key=settings.anthropic_api_key.get_secret_value())
    if p == "local":
        return OpenAICompatibleProvider(name="local", model=settings.local_model,
                                        base_url=settings.local_base_url, api_key=None,
                                        strict_schema=settings.local_strict_schema)
    raise ProviderConfigError(f"unknown provider {p}")  # pragma: no cover


@dataclass
class AIOutcome(Generic[T]):
    result: T | None
    error: str | None
    provider: str
    model: str
    attempts: int
    latency_ms: float
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    prompt_version: str = PROMPT_VERSION

    @property
    def ok(self) -> bool:
        return self.result is not None


class AIService:
    def __init__(self, settings: Settings | None = None, provider: AIProvider | None = None) -> None:
        self.settings = settings or get_settings()
        self.provider = provider or build_provider(self.settings)

    # ------------------------------------------------------------------ public
    def extract_document(self, db: Session | None, *, text: str, accounts: Sequence[dict],
                         image_b64: str | None = None, image_mime: str | None = None,
                         business_name: str | None = None) -> AIOutcome[DocumentExtraction]:
        use_image = bool(image_b64) and self.provider.supports_images
        business = self.settings.business_name if business_name is None else business_name
        system, user = extraction_messages(text, accounts, self.settings.max_document_chars, use_image, business)
        req = AIRequest(task="extract_document", system=system, user=user, schema_name="document_extraction",
                        json_schema=EXTRACTION_JSON_SCHEMA,
                        image_b64=image_b64 if use_image else None, image_mime=image_mime,
                        payload={"text": text, "accounts": list(accounts), "business_name": business})
        return self._run(db, req, DocumentExtraction, items=1)

    def categorize(self, db: Session | None, *, transactions: Sequence[dict], accounts: Sequence[dict]
                   ) -> AIOutcome[CategorizationBatch]:
        system, user = categorization_messages(transactions, accounts, self.settings.max_document_chars)
        req = AIRequest(task="categorize", system=system, user=user, schema_name="transaction_categories",
                        json_schema=CATEGORIZATION_JSON_SCHEMA,
                        payload={"transactions": list(transactions), "accounts": list(accounts)})
        return self._run(db, req, CategorizationBatch, items=len(transactions))

    def cost(self, input_tokens: int, output_tokens: int) -> float | None:
        if self.provider.name == "mock":
            return 0.0
        s = self.settings
        if s.ai_input_cost_per_mtok is None or s.ai_output_cost_per_mtok is None:
            return None
        return round(input_tokens / 1e6 * s.ai_input_cost_per_mtok
                     + output_tokens / 1e6 * s.ai_output_cost_per_mtok, 6)

    # ----------------------------------------------------------------- private
    def _run(self, db: Session | None, req: AIRequest, model_cls: type[T], items: int) -> AIOutcome[T]:
        attempts = 0
        total_in = total_out = 0
        total_latency = 0.0
        last_error = "unknown error"
        max_attempts = 1 + self.settings.ai_max_retries
        while attempts < max_attempts:
            attempts += 1
            start = time.perf_counter()
            estimated = False
            try:
                resp = self.provider.complete(req, timeout=self.settings.ai_timeout_seconds)
                latency = (time.perf_counter() - start) * 1000
                total_in += resp.input_tokens
                total_out += resp.output_tokens
                estimated = resp.tokens_estimated
                total_latency += latency
                try:
                    parsed = model_cls.model_validate(resp.data)
                except ValidationError as exc:
                    last_error = f"schema validation failed: {exc.error_count()} error(s)"
                    self._record(db, req.task, items, resp.input_tokens, resp.output_tokens, estimated,
                                 latency, False, last_error)
                    continue
                self._record(db, req.task, items, resp.input_tokens, resp.output_tokens, estimated,
                             latency, True, None)
                return AIOutcome(parsed, None, self.provider.name, self.provider.model, attempts,
                                 round(total_latency, 2), total_in, total_out, self.cost(total_in, total_out))
            except ProviderError as exc:
                latency = (time.perf_counter() - start) * 1000
                total_latency += latency
                last_error = str(exc)
                self._record(db, req.task, items, 0, 0, estimated, latency, False, last_error)
                if not exc.retryable:
                    break
                if attempts < max_attempts:
                    time.sleep(min(0.5 * attempts, 2.0))
        return AIOutcome(None, last_error, self.provider.name, self.provider.model, attempts,
                         round(total_latency, 2), total_in, total_out, self.cost(total_in, total_out))

    def _record(self, db: Session | None, op: str, items: int, tin: int, tout: int, estimated: bool,
                latency: float, success: bool, error: str | None) -> None:
        if db is None:
            return
        db.add(AIUsage(provider=self.provider.name, model=self.provider.model, operation=op, items=items,
                       input_tokens=tin, output_tokens=tout, tokens_estimated=estimated,
                       latency_ms=round(latency, 2), cost_usd=self.cost(tin, tout), success=success,
                       error=(error or "")[:255] or None))
