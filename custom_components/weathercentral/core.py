"""Provider-independent current-reading normalization (no HA dependency)."""
from datetime import datetime
import math

# attr, canonical unit, unit attribute, accepted factors
FIELDS = {
    "temperature": ("temperature", "°C", "temperature_unit", {}),
    "apparent_temperature": ("apparent_temperature", "°C", "temperature_unit", {}),
    "dew_point": ("dew_point", "°C", "temperature_unit", {}),
    "humidity": ("humidity", "%", None, {"%": 1}),
    "cloud_coverage": ("cloud_coverage", "%", None, {"%": 1}),
    "wind_speed": ("wind_speed", "m/s", "wind_speed_unit", {"m/s": 1, "km/h": 1 / 3.6, "mph": 0.44704, "kn": 0.514444, "ft/s": 0.3048}),
    "wind_gust": ("wind_gust_speed", "m/s", "wind_speed_unit", {"m/s": 1, "km/h": 1 / 3.6, "mph": 0.44704, "kn": 0.514444, "ft/s": 0.3048}),
    "pressure": ("pressure", "hPa", "pressure_unit", {"hPa": 1, "mbar": 1, "Pa": 0.01, "kPa": 10, "inHg": 33.8638866667, "mmHg": 1.33322387415}),
    "visibility": ("visibility", "km", "visibility_unit", {"km": 1, "m": 0.001, "mi": 1.609344}),
}


def normalize(field, raw, unit):
    """Convert supported units; reject absent, malformed or nonfinite data."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (ValueError, TypeError, OverflowError):
        return None
    if not math.isfinite(value):
        return None
    _, target, _, factors = FIELDS[field]
    if target == "°C":
        if unit == "°F":
            value = (value - 32) * 5 / 9
        elif unit == "K":
            value -= 273.15
        elif unit != "°C":
            return None
        return value if math.isfinite(value) and value >= -273.15 else None
    factor = factors.get(unit)
    if factor is None:
        return None
    result = value * factor
    if not math.isfinite(result) or result < 0:
        return None
    if target == "%" and result > 100:
        return None
    return result


def freshness(timestamp, now, policy=(45, 120)):
    """Generic provisional policy using HA state-update time."""
    if not isinstance(timestamp, datetime) or timestamp.tzinfo is None:
        return "unknown", None
    age = max(0, (now - timestamp).total_seconds() / 60)
    return ("fresh" if age <= policy[0] else "aging" if age <= policy[1] else "stale"), age


def reading(field, source, raw, unit, now):
    value = normalize(field, raw, unit)
    if value is None:
        return None
    timestamp = source.get("issued") or source.get("updated")
    status, age = freshness(timestamp, now, source.get("profile", {}).get("current_policy", (45, 120)))
    return {
        "value": value,
        "unit": FIELDS[field][1],
        "source_entity": source["entity_id"],
        "source_label": source.get("label") or source["entity_id"],
        "source_unit": unit,
        "freshness": status,
        "age_minutes": age,
        "updated": timestamp.isoformat() if isinstance(timestamp, datetime) and timestamp.tzinfo else None,
        "timestamp_basis": "model_issued" if source.get("issued") else "ha_state_update",
        "provider_id": source.get("profile", {}).get("id"),
        "model_family": source.get("profile", {}).get("model_family"),
    }


def snapshot(sources, now, use_fallbacks=True, road=None):
    """Resolve current fields without interpolating or averaging sources."""
    readings = {}
    per_source = {}
    for source in sources:
        fields = {}
        if source.get("state") not in (None, "unknown", "unavailable"):
            attrs = source.get("attributes", {})
            for field, (attr, _, unit_attr, _) in FIELDS.items():
                item = reading(field, source, attrs.get(attr),
                               attrs.get(unit_attr) if unit_attr else "%", now)
                if item is not None:
                    fields[field] = item
            for field, sensor in source.get("provider_sensors", {}).items():
                if field not in FIELDS or sensor.get("state") in (None, "unknown", "unavailable"):
                    continue
                item = reading(field, sensor, sensor["state"], sensor.get("attributes", {}).get("unit_of_measurement"), now)
                if item is not None and (item["freshness"] != "stale" or field not in fields or fields[field]["freshness"] == "stale"):
                    fields[field] = item
        per_source[source["entity_id"]] = fields
    for field in FIELDS:
        candidates = [
            (index, per_source[source["entity_id"]][field])
            for index, source in enumerate(sources)
            if (index == 0 or use_fallbacks)
            and field in per_source[source["entity_id"]]
        ]
        if not candidates:
            readings[field] = None
            continue
        index, item = next(
            ((i, r) for i, r in candidates if r["freshness"] != "stale"),
            candidates[0],
        )
        readings[field] = dict(item, fallback_level=index)
    road_reading = None
    if road and road.get("state") not in (None, "unknown", "unavailable"):
        road_reading = reading("temperature", road, road["state"],
                               road.get("attributes", {}).get("unit_of_measurement"), now)
    return {
        "schema_version": 1,
        "source_order": [s["entity_id"] for s in sources],
        "providers": {s["entity_id"]: s.get("profile", {}) for s in sources},
        "use_fallbacks": use_fallbacks,
        "readings": readings,
        "per_source": per_source,
        "road_temperature": road_reading,
        "usable_source_count": sum(
            any(r["freshness"] != "stale" for r in fields.values())
            for fields in per_source.values()
        ),
    }
