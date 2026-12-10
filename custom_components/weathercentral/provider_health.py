"""Optional provider status evidence. No HA dependency or external requests."""
from datetime import datetime
import math

STATES = {"current": "current", "aktuell": "current", "stale": "stale",
          "gammal data": "stale", "stale data": "stale",
          "no_data": "no_data", "ingen data": "no_data", "no data": "no_data"}


def parse_stamp(raw):
    if isinstance(raw, str):
        try:
            raw = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    return raw if isinstance(raw, datetime) and raw.tzinfo else None


def read_health(sensor):
    attrs = sensor.get("attributes", {})
    state = STATES.get(str(sensor.get("state")).strip().casefold(), "unknown")
    success = parse_stamp(attrs.get("last_success_at_iso")) or parse_stamp(attrs.get("last_success_at"))
    try:
        ttl = float(attrs.get("ttl_minutes"))
        if not math.isfinite(ttl) or ttl <= 0 or isinstance(attrs.get("ttl_minutes"), bool):
            ttl = None
    except (ValueError, TypeError, OverflowError):
        ttl = None
    return {"entity_id": sensor["entity_id"], "state": state,
            "last_success_at": success, "ttl_minutes": ttl}


def health_report(health, now):
    if not health:
        return None
    stamp = health.get("last_success_at")
    age = max(0, (now - stamp).total_seconds() / 60) if stamp else None
    state = health["state"]
    ttl = health.get("ttl_minutes")
    if state == "current" and age is not None and ttl is not None and age > ttl:
        state = "stale"
    return {"entity_id": health["entity_id"], "state": state,
            "last_success_at": stamp.isoformat() if stamp else None,
            "age_minutes": age, "ttl_minutes": ttl}


def health_state(source, now):
    return (health_report(source.get("provider_health"), now) or {}).get("state")


def source_clock(source, default, default_basis, now):
    """Use actual successful-fetch time, never a recent failed poll."""
    health = source.get("provider_health") or {}
    stamp = health.get("last_success_at")
    if stamp and health.get("state") in ("current", "stale") and stamp <= now:
        return stamp, "provider_last_success"
    return default, default_basis
