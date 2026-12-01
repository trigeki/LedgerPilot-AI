"""Deterministic offline provider — no network, no API charges."""

from __future__ import annotations

import json

from app.ai.heuristics import extract_fields, keyword_categorize
from app.ai.providers.base import AIRequest, ProviderError, ProviderResponse


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class MockProvider:
    name = "mock"
    model = "mock-deterministic-v1"
    supports_images = False

    def __init__(self, fail_mode: str | None = None) -> None:
        # fail_mode is used by tests: "error" | "malformed" | "bad_account"
        self.fail_mode = fail_mode

    def complete(self, request: AIRequest, timeout: float) -> ProviderResponse:
        if self.fail_mode == "error":
            raise ProviderError("simulated provider outage")
        if request.task == "extract_document":
            data = self._extract(request)
        elif request.task == "categorize":
            data = self._categorize(request)
        else:  # pragma: no cover
            raise ProviderError(f"unknown task {request.task}", retryable=False)
        if self.fail_mode == "malformed":
            data = {"unexpected": "shape"}
        out = json.dumps(data)
        return ProviderResponse(
            data=data,
            input_tokens=_estimate_tokens(request.system + request.user),
            output_tokens=_estimate_tokens(out),
            tokens_estimated=True,
            raw_model=self.model,
        )

    def _extract(self, request: AIRequest) -> dict:
        text: str = request.payload.get("text") or ""
        accounts = request.payload.get("accounts", [])
        business = request.payload.get("business_name") or ""
        fields = extract_fields(text, (business,) if business else ())
        found = [k for k in ("vendor", "document_date", "total") if fields.get(k)]
        cat_text = " ".join([fields.get("vendor") or "", *(li["description"] for li in fields["line_items"])])
        sign = 1 if fields["direction"] == "income" else -1
        if not text.strip():
            code, conf, why = None, 0.0, "No machine-readable text; the mock provider cannot read images."
        else:
            code, conf, why = keyword_categorize(cat_text + " " + text[:400], sign, accounts)
        field_conf = len(found) / 3
        vendor = fields.get("counterparty") if fields["direction"] == "income" else fields.get("vendor")
        return {
            "document_type": fields["document_type"],
            "direction": fields["direction"],
            "vendor": vendor or fields.get("vendor"),
            "document_date": fields["document_date"],
            "invoice_number": fields["invoice_number"],
            "currency": fields["currency"],
            "subtotal": fields["subtotal"],
            "tax": fields["tax"],
            "total": fields["total"],
            "line_items": fields["line_items"],
            "suggested_account_code": code,
            "confidence": round(min(conf, 0.5 + field_conf / 2), 3),
            "explanation": why,
            "suspicious_content": False,  # detection is done by the guard, not the mock
        }

    def _categorize(self, request: AIRequest) -> dict:
        accounts = request.payload.get("accounts", [])
        results = []
        for t in request.payload.get("transactions", []):
            code, conf, why = keyword_categorize(
                f"{t.get('vendor') or ''} {t['description']}", t["amount_cents"], accounts
            )
            if self.fail_mode == "bad_account":
                code = "0000-NOT-REAL"
            results.append({"transaction_ref": t["ref"], "account_code": code, "confidence": conf,
                            "explanation": why})
        return {"results": results}
