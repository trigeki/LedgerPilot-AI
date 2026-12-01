"""Append-only, hash-chained audit log.

Each event stores `hash = sha256(prev_hash + canonical_json(event))`. Editing or
deleting any historical row breaks the chain, which `verify_chain` detects.
The log is tamper-*evident*, not tamper-proof: someone with DB write access can
rebuild the chain, so production deployments should also ship events to
write-once storage (see SECURITY.md).
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent

GENESIS = "0" * 64
_SENSITIVE_KEYS = {"api_key", "authorization", "token", "password", "secret"}


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: ("[REDACTED]" if k.lower() in _SENSITIVE_KEYS else _scrub(v)) for k, v in value.items()
        }
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


def _canonical(ts: datetime, actor: str, event_type: str, entity_type: str | None,
               entity_id: int | None, payload: dict[str, Any]) -> str:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return json.dumps(
        {
            "ts": ts.astimezone(UTC).isoformat(),
            "actor": actor,
            "event_type": event_type,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "payload": payload,
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def _digest(prev_hash: str, canonical: str) -> str:
    return hashlib.sha256((prev_hash + canonical).encode()).hexdigest()


def log_event(
    db: Session,
    *,
    actor: str,
    event_type: str,
    entity_type: str | None = None,
    entity_id: int | None = None,
    payload: dict[str, Any] | None = None,
) -> AuditEvent:
    payload = json.loads(json.dumps(_scrub(payload or {}), default=str))
    last = db.scalar(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(1))
    prev_hash = last.hash if last else GENESIS
    ts = datetime.now(UTC)
    event = AuditEvent(
        ts=ts,
        actor=actor,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        payload=payload,
        prev_hash=prev_hash,
        hash=_digest(prev_hash, _canonical(ts, actor, event_type, entity_type, entity_id, payload)),
    )
    db.add(event)
    db.flush()
    return event


def verify_chain(db: Session) -> dict[str, Any]:
    prev = GENESIS
    count = 0
    for ev in db.scalars(select(AuditEvent).order_by(AuditEvent.id)):
        expected = _digest(prev, _canonical(ev.ts, ev.actor, ev.event_type, ev.entity_type,
                                            ev.entity_id, ev.payload))
        if ev.prev_hash != prev or ev.hash != expected:
            return {"valid": False, "events_checked": count, "first_invalid_event_id": ev.id}
        prev = ev.hash
        count += 1
    return {"valid": True, "events_checked": count, "first_invalid_event_id": None}
