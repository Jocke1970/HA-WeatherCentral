"""Synchronized comparison samples without fallback or invented values."""
from .core import FIELDS

HISTORY_FIELDS = ("temperature", "humidity", "wind_speed", "wind_gust", "pressure", "cloud_coverage")


def sample_history(snapshot, now):
    """Retain measured/normalized source values and explicit missing samples."""
    out = {}
    for source in snapshot["source_order"]:
        values = snapshot["per_source"].get(source, {})
        for field in HISTORY_FIELDS:
            item = values.get(field)
            usable = item is not None and item["freshness"] in ("fresh", "aging")
            out[(source, field)] = {
                "value": item["value"] if usable else None,
                "sampled_at": now.isoformat(),
                "source_entity": item["source_entity"] if item else source,
                "source_updated": item.get("updated") if item else None,
                "freshness": item["freshness"] if item else "unknown",
                "unit": FIELDS[field][1],
            }
    return out
