"""Normalize and select whole forecast series, independent of HA runtime."""
from datetime import datetime, timedelta, timezone
import math

from .core import normalize, freshness
from .provider_health import health_report, health_state

FIELDS = {
    "temperature": ("temperature", "temperature_unit"),
    "templow": ("temperature", "temperature_unit"),
    "apparent_temperature": ("apparent_temperature", "temperature_unit"),
    "dew_point": ("dew_point", "temperature_unit"),
    "pressure": ("pressure", "pressure_unit"),
    "wind_speed": ("wind_speed", "wind_speed_unit"),
    "wind_gust_speed": ("wind_gust", "wind_speed_unit"),
    "humidity": ("humidity", None),
    "cloud_coverage": ("cloud_coverage", None),
    "precipitation_probability": ("humidity", None),
    "precipitation_frozen_part": ("humidity", None),
    "probability_of_frozen_precipitation": ("humidity", None),
}


def parse_time(raw):
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else None
    if not isinstance(raw, str):
        return None
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return value if value.tzinfo else None


def number(raw):
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def normalize_entry(entry, units):
    if not isinstance(entry, dict):
        return None
    timestamp = parse_time(entry.get("datetime"))
    if timestamp is None:
        return None
    result = {"datetime": timestamp.astimezone(timezone.utc).isoformat(),
              "condition": entry.get("condition") if isinstance(entry.get("condition"), str) else None,
              "is_daytime": entry.get("is_daytime") if isinstance(entry.get("is_daytime"), bool) else None}
    for key, (field, unit_attr) in FIELDS.items():
        result[key] = normalize(field, entry.get(key), units.get(unit_attr) if unit_attr else "%")
    amount = number(entry.get("precipitation"))
    factor = {"mm": 1, "cm": 10, "in": 25.4}.get(units.get("precipitation_unit"))
    result["precipitation"] = amount * factor if amount is not None and amount >= 0 and factor is not None else None
    ice = number(entry.get("ice_accumulation"))
    result["ice_accumulation"] = ice * factor if ice is not None and ice >= 0 and factor is not None else None
    category = number(entry.get("precipitation_category", entry.get("pcat")))
    result["precipitation_category"] = category if category is not None and category.is_integer() and category >= 0 else None
    bearing = number(entry.get("wind_bearing"))
    result["wind_bearing"] = bearing if bearing is not None and 0 <= bearing <= 360 else (
        entry.get("wind_bearing") if isinstance(entry.get("wind_bearing"), str) and entry["wind_bearing"].upper() in
        ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW") else None)
    if all(value is None for key, value in result.items() if key != "datetime"):
        return None
    return result


def normalize_series(entries, units):
    """Discard invalid records and duplicate timestamps, retain a single source."""
    if not isinstance(entries, list):
        return []
    by_time = {}
    for entry in entries:
        item = normalize_entry(entry, units)
        if item is not None:
            by_time.setdefault(item["datetime"], item)
    return sorted(by_time.values(), key=lambda item: parse_time(item["datetime"]))


def describe_series(stored, source, kind, now, failed=False):
    """A receipt timestamp is not proof of upstream model freshness."""
    policy = source["profile"]["forecast_policy"]
    issued = stored.get("issued")
    success = stored.get("provider_last_success")
    timestamp = issued or success or stored["received"]
    status, age = freshness(timestamp, now, policy)
    if failed or health_state(source, now) in ("stale", "no_data"):
        status = "stale"
    # Retain today's daily forecast and the current hourly interval.
    grace = timedelta(hours=1) if kind == "hourly" else timedelta(days=1)
    forecast = [item for item in stored["forecast"]
                if parse_time(item["datetime"]) + grace > now]
    if health_state(source, now) == "no_data":
        forecast = []
    return {"source_entity": source["entity_id"], "source_label": source["profile"]["label"],
            "provider_id": source["profile"]["id"], "model_family": source["profile"]["model_family"],
            "type": kind, "forecast": forecast, "freshness": status, "age_minutes": age,
            "timestamp": timestamp.isoformat(), "timestamp_basis": "model_issued" if issued else "provider_last_success" if success else "service_received",
            "provider_health": health_report(source.get("provider_health"), now),
            "fetch_failed": failed, "freshness_policy": policy}


def select_series(candidates, allow_fallback=True):
    """Select one nonempty, nonstale whole series or the best stale series."""
    valid = [dict(series, fallback_level=index) for index, series in enumerate(candidates)
             if (index == 0 or allow_fallback) and series and series["forecast"]]
    return next((series for series in valid if series["freshness"] != "stale"),
                valid[0] if valid else None)


def summary_facts(series):
    """Structured facts for localized overview rendering."""
    days = (series or {}).get("forecast", [])[:7]
    if not days:
        return None
    wet_conditions = {"rainy", "pouring", "lightning", "lightning-rainy", "snowy-rainy", "snowy", "hail"}
    wet = [row["datetime"] for row in days if row.get("condition") in wet_conditions
           or (row.get("precipitation") is not None and row["precipitation"] > 0)]
    known = any(row.get("condition") is not None or row.get("precipitation") is not None for row in days)
    highs = [row for row in days if row.get("temperature") is not None]
    highest = max(highs, key=lambda row: row["temperature"]) if highs else None
    return {"wet_days": wet[:3], "precipitation_known": known,
            "highest": {"datetime": highest["datetime"], "value": highest["temperature"]} if highest else None}
