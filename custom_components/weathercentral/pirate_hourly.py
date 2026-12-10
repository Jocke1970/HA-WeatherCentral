"""Optional Pirate hourly sensor adapter, scoped by registry metadata.

Do not discover an unselected Pirate source or guess entity IDs. Actual
translation/unique-id patterns must be checked against installed integrations.
"""
from datetime import timedelta
import re

from homeassistant.helpers import entity_registry as er

from .core import normalize, freshness
from .ha_sources import state_data

KEYS = {"temperature": "temperature", "dew_point": "dew_point",
        "precip_intensity": "precipitation_rate", "ice_accumulation": "ice_accumulation",
        "precip": "condition", "precip_probability": "precipitation_probability"}


def legacy_hourly_series(hass, source, now, standard):
    if source["profile"]["id"] != "pirateweather":
        return None
    registry = er.async_get(hass)
    weather = registry.async_get(source["entity_id"])
    if weather is None or not weather.config_entry_id:
        return None
    related = [e for e in registry.entities.values()
               if e.platform == weather.platform and e.config_entry_id == weather.config_entry_id
               and not e.disabled_by]
    if not weather.device_id and sum(e.entity_id.startswith("weather.") for e in related) != 1:
        return None
    matches = {}
    for entry in related:
        if not entry.entity_id.startswith("sensor.") or (weather.device_id and entry.device_id != weather.device_id):
            continue
        for key in (entry.translation_key, entry.unique_id):
            if not isinstance(key, str):
                continue
            match = re.search(r"(?:^|[_-])(temperature|dew_point|precip_intensity|ice_accumulation|precip_probability|precip)[_-](\d{1,2})h$", key)
            if match and 1 <= int(match.group(2)) <= 12:
                index = (int(match.group(2)), KEYS[match.group(1)])
                matches.setdefault(index, set()).add(entry.entity_id)
                break
    rows = {}
    timestamps = []
    for (hour, field), ids in matches.items():
        if len(ids) != 1:
            continue
        sensor = state_data(hass, next(iter(ids)))
        status, _ = freshness(sensor["updated"], now, (35, 120))
        if status not in ("fresh", "aging") or sensor["state"] in (None, "unknown", "unavailable"):
            continue
        raw, unit = sensor["state"], sensor["attributes"].get("unit_of_measurement")
        if field in ("temperature", "dew_point"):
            value = normalize("temperature", raw, unit)
        elif field == "precipitation_rate":
            # A one-hour forecast rate is used as evidence, not a daily total.
            value = normalize("precipitation_rate", raw, unit)
        elif field == "ice_accumulation":
            value = normalize("precipitation", raw, unit)
        elif field == "precipitation_probability":
            value = normalize("humidity", raw, unit)
        else:
            value = str(raw).lower()
        if value is not None:
            rows.setdefault(hour, {})[field] = value
            timestamps.append(sensor["updated"])
    rich = sum(row.get("temperature") is not None and
               (row.get("dew_point") is not None or row.get("ice_accumulation") is not None)
               for row in rows.values())
    if rich < 6:
        return None
    if standard and standard.get("freshness") in ("fresh", "aging") and sum(
            row.get("temperature") is not None and row.get("dew_point") is not None
            for row in standard["forecast"][:12]) >= 6:
        return None
    oldest = min(timestamps)
    status, age = freshness(oldest, now, (35, 120))
    # Relative forecast offsets, anchored to the latest observation cycle.
    anchor = max(timestamps).replace(minute=0, second=0, microsecond=0)
    forecast = [dict(row, datetime=(anchor + timedelta(hours=hour)).isoformat())
                for hour, row in sorted(rows.items())]
    return {"source_entity": source["entity_id"], "source_label": source["profile"]["label"],
            "provider_id": "pirateweather", "source_kind": "provider_hourly_sensors",
            "freshness": status, "age_minutes": age, "timestamp": oldest.isoformat(),
            "freshness_policy": (35, 120), "forecast": forecast, "fetch_failed": False}
