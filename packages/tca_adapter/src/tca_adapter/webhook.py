"""Official Turnitin Core API (TCA v1) webhook verifier and event parser."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any

_HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_SAFE_EVENT_RE = re.compile(r"^[A-Za-z0-9._:\-]{2,80}$")
MAX_FIELD_LEN = 128
MAX_TIMESTAMP_SKEW_SECONDS = 300


@dataclass(frozen=True)
class TcaWebhookEvent:
    """Validated TCA v1 webhook notification event."""

    event_type: str
    submission_id: str
    status: str
    raw: Mapping[str, Any]
    delivery_id: str = ""


def verify_tca_signature(
    payload: bytes, signature_header: str, signing_secret: str
) -> bool:
    """Verify X-Turnitin-Signature via constant-time ASCII-safe HMAC-SHA256."""
    if not payload or not signature_header or not signing_secret.strip():
        return False
    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided = provided[7:]
    if not _HEX64_RE.match(provided):
        return False
    expected = hmac.new(
        signing_secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(
        expected.lower().encode("ascii"),
        provided.lower().encode("ascii"),
    )


def _require_str_field(
    decoded: dict[str, Any],
    keys: tuple[str, ...],
    *,
    required: bool = False,
    label: str,
) -> str:
    for key in keys:
        val = decoded.get(key)
        if val is None:
            continue
        if not isinstance(val, str):
            raise ValueError(f"Field webhook TCA '{label}' harus bertipe string.")
        cleaned = val.strip()
        if len(cleaned) > MAX_FIELD_LEN:
            raise ValueError(
                f"Field webhook TCA '{label}' melebihi batas {MAX_FIELD_LEN} karakter."
            )
        if cleaned:
            return cleaned
    if required:
        raise ValueError(f"Payload webhook TCA wajib menyertakan '{label}'.")
    return ""


def parse_tca_webhook_event(
    payload: bytes,
    *,
    now_utc: datetime | None = None,
    max_skew_seconds: int = MAX_TIMESTAMP_SKEW_SECONDS,
) -> TcaWebhookEvent:
    """Parse and validate a JSON TCA v1 webhook payload with type & replay guards."""
    try:
        decoded = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Payload webhook TCA bukan JSON UTF-8 valid.") from exc

    if not isinstance(decoded, dict):
        raise ValueError("Payload webhook TCA harus berupa objek JSON.")

    event_type = _require_str_field(
        decoded, ("event_type", "event"), required=True, label="event_type"
    )
    if not _SAFE_EVENT_RE.match(event_type):
        raise ValueError("Format 'event_type' webhook TCA tidak valid.")

    submission_id = _require_str_field(
        decoded, ("submission_id", "id"), required=True, label="submission_id"
    )
    status = _require_str_field(decoded, ("status",), required=False, label="status")
    delivery_id = _require_str_field(
        decoded, ("delivery_id", "event_id"), required=False, label="delivery_id"
    )

    raw_ts = decoded.get("timestamp")
    if raw_ts is not None:
        if not isinstance(raw_ts, str):
            raise ValueError("Field 'timestamp' webhook TCA harus string ISO-8601.")
        try:
            ts = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=UTC)
        except ValueError as exc:
            raise ValueError("Format 'timestamp' webhook TCA tidak valid.") from exc
        ref_now = now_utc or datetime.now(UTC)
        if abs((ref_now - ts).total_seconds()) > max_skew_seconds:
            raise ValueError("Timestamp webhook TCA kedaluwarsa (anti-replay).")

    return TcaWebhookEvent(
        event_type=event_type,
        submission_id=submission_id,
        status=status,
        raw=MappingProxyType(dict(decoded)),
        delivery_id=delivery_id,
    )
