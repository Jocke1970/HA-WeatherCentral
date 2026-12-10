"""Provider-independent current-reading normalization (no HA dependency)."""
from datetime import datetime
import math

from .analysis import comparison, consensus
from .provider_health import health_report, health_state, source_clock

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
    "wind_bearing": ("wind_bearing", "°", None, {"°": 1}),
    "precipitation": ("precipitation", "mm", "precipitation_unit", {"mm": 1, "cm": 10, "in": 25.4}),
    "precipitation_rate": ("precipitation_rate", "mm/h", "precipitation_rate_unit", {"mm/h": 1, "in/h": 25.4}),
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
    if field == "wind_bearing":
        return result % 360 if result <= 360 else None
    if target == "%" and result > 100:
        return None
    return result


def freshness(timestamp, now, policy=(45, 120)):
    """Generic provisional policy using HA state-update time."""
    if not isinstance(timestamp, datetime) or timestamp.tzinfo is None:
        return "unknown", None
    age = max(0, (now - timestamp).total_seconds() / 60)
    return ("fresh" if age <= policy[0] else "aging" if age <= policy[1] else "stale"), age


def current_freshness(source, now):
    timestamp, basis = source_clock(source, source.get("issued") or source.get("updated"),
                                    "model_issued" if source.get("issued") else "ha_state_update", now)
    status, age = freshness(timestamp, now, source.get("profile", {}).get("current_policy", (45, 120)))
    if health_state(source, now) in ("stale", "no_data"):
        status = "stale"
    return timestamp, basis, status, age


def reading(field, source, raw, unit, now):
    if health_state(source, now) == "no_data":
        return None
    value = normalize(field, raw, unit)
    if value is None:
        return None
    timestamp, basis, status, age = current_freshness(source, now)
    return {
        "value": value,
        "unit": FIELDS[field][1],
        "source_entity": source["entity_id"],
        "source_label": source.get("label") or source["entity_id"],
        "source_unit": unit,
        "freshness": status,
        "age_minutes": age,
        "updated": timestamp.isoformat() if isinstance(timestamp, datetime) and timestamp.tzinfo else None,
        "timestamp_basis": basis,
        "provider_health": health_report(source.get("provider_health"), now),
        "provider_id": source.get("profile", {}).get("id"),
        "model_family": source.get("profile", {}).get("model_family"),
    }


def snapshot(sources, now, use_fallbacks=True, road=None, *, overrides=None, recovery=None, consensus_enabled=False):
    """Resolve current fields without interpolating or averaging sources."""
    readings = {}
    per_source = {}
    source_candidates = {}
    overrides = overrides or {}
    for source in sources:
        fields = {}
        candidates_by_field = {}
        if source.get("state") not in (None, "unknown", "unavailable") and health_state(source, now) != "no_data":
            attrs = source.get("attributes", {})
            for field, (attr, target, unit_attr, _) in FIELDS.items():
                item = reading(field, source, attrs.get(attr),
                               attrs.get(unit_attr) if unit_attr else target, now)
                sensor = source.get("provider_sensors", {}).get(field)
                preferred = None
                if sensor and sensor.get("state") not in (None, "unknown", "unavailable"):
                    preferred = reading(field, sensor, sensor["state"], sensor.get("attributes", {}).get("unit_of_measurement"), now)
                candidates = [dict(r, role=role) for r, role in
                              ((preferred, "provider"), (item, "weather")) if r is not None]
                if candidates:
                    candidates_by_field[field] = candidates
                    fields[field] = next((r for r in candidates if r["freshness"] != "stale"), candidates[0])
        # Derive dew point only from matching provider data, never mixed sources.
        if "dew_point" not in fields and "temperature" in fields and "humidity" in fields:
            t, h = fields["temperature"], fields["humidity"]
            if t["source_entity"] == h["source_entity"] and t["freshness"] in ("fresh", "aging") and h["freshness"] in ("fresh", "aging") and 0 < h["value"] <= 100 and -80 <= t["value"] <= 60:
                gamma = math.log(h["value"] / 100) + 17.62 * t["value"] / (243.12 + t["value"])
                dew = 243.12 * gamma / (17.62 - gamma)
                item = dict(t, value=dew, role="derived", source_unit="°C", derived=True)
                if h["freshness"] == "aging":
                    item["freshness"] = "aging"
                fields["dew_point"] = item
                candidates_by_field["dew_point"] = [item]
        per_source[source["entity_id"]] = fields
        source_candidates[source["entity_id"]] = candidates_by_field
    for field in FIELDS:
        candidates = []
        seen = set()

        def add(item, slot):
            if item and item["source_entity"] not in seen:
                seen.add(item["source_entity"])
                candidates.append(dict(item, fallback_level=slot, priority_rank=len(candidates)))

        manual = overrides.get(field, {})
        for role in ("primary", "fallback"):
            if role == "fallback" and not use_fallbacks:
                continue
            sensor = manual.get(role)
            if sensor and sensor.get("state") not in (None, "unknown", "unavailable"):
                item = reading(field, sensor, sensor["state"], sensor.get("attributes", {}).get("unit_of_measurement"), now)
                if item:
                    add(dict(item, role="manual_" + role), 0)
        for index, source in enumerate(sources):
            if index and not use_fallbacks:
                break
            for item in source_candidates[source["entity_id"]].get(field, []):
                add(item, index)
        if recovery:
            readings[field] = recovery.choose(field, candidates, now)
        else:
            readings[field] = next((item for item in candidates if item["freshness"] != "stale"),
                                   candidates[0] if candidates else None)
    road_reading = None
    if road and road.get("state") not in (None, "unknown", "unavailable"):
        road_reading = reading("temperature", road, road["state"],
                               road.get("attributes", {}).get("unit_of_measurement"), now)
    order = [s["entity_id"] for s in sources]
    conditions = []
    for index, source in enumerate(sources):
        if index and not use_fallbacks:
            break
        if source.get("state") in (None, "unknown", "unavailable") or health_state(source, now) == "no_data":
            continue
        timestamp, _, status, _ = current_freshness(source, now)
        conditions.append({"value": source["state"], "source_entity": source["entity_id"],
                           "source_label": source.get("profile", {}).get("label", source.get("label") or source["entity_id"]),
                           "freshness": status, "updated": timestamp.isoformat() if isinstance(timestamp, datetime) and timestamp.tzinfo else None,
                           "fallback_level": index})
    condition = next((item for item in conditions if item["freshness"] != "stale"), conditions[0] if conditions else None)
    return {
        "schema_version": 1,
        "condition": condition,
        "comparison": comparison(per_source, order),
        "consensus": consensus(per_source, order, consensus_enabled),
        "source_order": [s["entity_id"] for s in sources],
        "providers": {s["entity_id"]: s.get("profile", {}) for s in sources},
        "provider_health": {s["entity_id"]: health_report(s.get("provider_health"), now)
                            for s in sources if s.get("provider_health")},
        "use_fallbacks": use_fallbacks,
        "readings": readings,
        "per_source": per_source,
        "road_temperature": road_reading,
        "usable_source_count": sum(
            any(r["freshness"] != "stale" for r in fields.values())
            for fields in per_source.values()
        ),
    }
