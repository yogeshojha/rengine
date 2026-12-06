"""The out-of-band callback a finding carries."""

from __future__ import annotations

from datetime import UTC, datetime

from app.services.ask.source import Source, day
from shared.definitions.ask import MAX_CALLBACK_CHARS, AskPart
from shared.definitions.oast import INTERACTION_RAW_LABELS
from shared.models.vulnerability import VulnerabilityRead
from shared.services.scan_resolve import redact_message

PROTOCOL = "protocol"
RECEIVED = "timestamp"
RECORD = "q-type"
SOURCE = "remote-address"
HOSTS = ("full-id", "unique-id")


def _when(stamp) -> str | None:
    try:
        at = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    if at.tzinfo is not None:
        at = at.astimezone(UTC)
    return f"{day(at)} {at:%H:%M} UTC"


def heard(v: VulnerabilityRead) -> tuple[str, str | None]:
    """The fact a recorded callback states: its channel and when it arrived."""
    seen = v.interaction or {}
    channel = str(seen.get(PROTOCOL) or "").upper()
    label = f"Callback received over {channel}" if channel else "Callback received"
    return label, _when(seen.get(RECEIVED)) if seen.get(RECEIVED) else None


def source(v: VulnerabilityRead) -> Source | None:
    seen = v.interaction or {}
    if not seen:
        return None
    channel = str(seen.get(PROTOCOL) or "").lower() or None
    out = Source(
        AskPart.CALLBACK.value,
        "callback",
        label="callback",
        recorded={
            "channel": channel,
            "received": seen.get(RECEIVED),
            "dns_record": seen.get(RECORD),
            "finding_recorded": v.discovered_at,
            "exchange_stored": any(seen.get(key) for key in INTERACTION_RAW_LABELS),
        },
    )
    out.write("source address", seen.get(SOURCE))
    out.write("callback host", next((seen[k] for k in HOSTS if seen.get(k)), None))
    for key, label in INTERACTION_RAW_LABELS.items():
        raw = seen.get(key)
        out.write(
            label.lower(),
            redact_message(raw) if isinstance(raw, str) else raw,
            MAX_CALLBACK_CHARS,
        )
    return out
