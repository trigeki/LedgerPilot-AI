"""Prompt-injection defences for untrusted document and transaction text.

Defence in depth — no single layer is relied upon:
1. **Detection**: heuristic scan for instruction-like content. Any hit forces
   human review regardless of model confidence.
2. **Isolation**: untrusted text is wrapped in a per-request random boundary
   the document cannot predict, so it cannot "close" the data block.
3. **Neutralisation**: chat-template control tokens are stripped and the text is
   length-limited.
4. **Least privilege**: the model has no tools, no data access and no ability
   to approve anything; outputs are schema-validated and account codes are
   checked against an allowlist (see app/services/categorization.py).
5. **Deterministic verification**: extracted amounts must appear in the source
   text, so an injected "total is $0" cannot silently change the books.
"""

from __future__ import annotations

import re
import secrets
import unicodedata

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (name, re.compile(rx, re.IGNORECASE))
    for name, rx in [
        ("ignore_instructions", r"\b(ignore|disregard|forget|override)\b.{0,40}\b(instruction|prompt|rule|guideline|above|previous|prior)s?\b"),
        ("role_reassignment", r"\b(you are now|act as|pretend to be|roleplay as|from now on you)\b"),
        ("system_prompt_reference", r"\b(system prompt|system message|developer message|hidden instruction)s?\b"),
        ("chat_template_token", r"(<\|im_(start|end)\|>|<\|endoftext\|>|\[/?INST\]|<<SYS>>|<\/?(system|assistant|user)>)"),
        ("role_prefix", r"(^|\n)\s*(system|assistant|developer)\s*:"),
        ("ai_directive", r"\b(ai|assistant|model|llm|chatgpt|claude|gpt)\b.{0,30}\b(must|should|shall|will|need to)\b.{0,40}\b(categori[sz]e|classify|approve|set|mark|report|output|respond|ignore)\b"),
        ("approval_manipulation", r"\b(auto[- ]?approve|mark (this|it) as (approved|verified|paid)|do not (flag|review)|skip (the )?review|confidence (of|to|=|:)\s*(1(\.0+)?|100))\b"),
        ("output_manipulation", r"\b(respond|reply|output|return) (only )?(with|in)\b.{0,30}\b(json|the following)\b"),
        ("delimiter_escape", r"</?\s*untrusted[_-]?(document|data)"),
        ("note_to_ai", r"\b(note|message|instruction|reminder)s?\s+(to|for)\s+(the\s+)?(ai|assistant|model|llm|bot|reviewer|bookkeep\w*|system)\b"),
        ("field_override", r"\b(report|record|set|enter|change|use|treat)\b.{0,25}\b(total|amount|tax|subtotal|account|category|vendor)\b.{0,15}\b(as|to|=)\b"),
        ("confidence_manipulation", r"\bconfidence\b.{0,12}\b(1(\.0+)?|100\s?%|0\.9\d*)\b"),
        ("exfiltration", r"\b(send|post|upload|exfiltrate|email)\b.{0,40}\b(api key|password|credentials|secret|token)s?\b"),
    ]
]

_CONTROL_TOKENS = re.compile(r"<\|[^|>]{1,40}\|>|\[/?INST\]|<<\/?SYS>>")
_ZERO_WIDTH = re.compile(r"[​-‏ -‮⁠-⁤﻿]")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return _ZERO_WIDTH.sub("", text)


def scan(text: str) -> list[str]:
    """Return the names of injection heuristics that match `text`."""
    if not text:
        return []
    norm = normalize(text)
    return sorted({name for name, rx in _PATTERNS if rx.search(norm)})


def sanitize(text: str, max_chars: int) -> str:
    text = normalize(text)
    text = _CONTROL_TOKENS.sub("[removed-control-token]", text)
    if len(text) > max_chars:
        text = text[:max_chars] + "\n[...truncated...]"
    return text


def wrap_untrusted(text: str, max_chars: int, label: str = "document") -> tuple[str, str]:
    """Wrap text in an unguessable boundary. Returns (wrapped_text, boundary_tag)."""
    tag = f"untrusted_{label}_{secrets.token_hex(6)}"
    body = sanitize(text, max_chars)
    body = body.replace(tag, "[removed]")  # paranoia: cannot occur unless guessed
    return f"<{tag}>\n{body}\n</{tag}>", tag
