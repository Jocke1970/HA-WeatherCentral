"""Heuristic 12-hour frost and ice risk; no HA dependency."""
from datetime import timedelta

from .forecast import parse_time, number
from .core import normalize, freshness

SMHI = {"smhi_local", "smhi"}
WET = {"rain", "rainy", "pouring", "sleet", "snow", "snowy", "snowy-rainy", "lightning-rainy", "freezing_rain", "freezing_drizzle"}
LIQUID = {"rain", "rainy", "pouring", "lightning-rainy", "freezing_rain", "freezing_drizzle"}


def timeline_entries(series, now):
    """Use a real time window rather than assuming every index is one hour."""
    if not series or series.get("freshness") not in ("fresh", "aging"):
        return []
    out = []
    for row in series.get("forecast", []):
        ts = parse_time(row.get("datetime"))
        if ts is None or ts + timedelta(hours=1) <= now or ts >= now + timedelta(hours=12):
            continue
        category = number(row.get("precipitation_category")) if series.get("provider_id") in SMHI else None
        out.append({"datetime": ts.isoformat(), "temp": number(row.get("temperature")),
                    "dew": number(row.get("dew_point")), "precip": number(row.get("precipitation")),
                    "precipRate": number(row.get("precipitation_rate")),
                    "precipProbability": number(row.get("precipitation_probability")),
                    "precipCategory": category, "frozenPart": number(row.get("precipitation_frozen_part")),
                    "frozenProbability": number(row.get("probability_of_frozen_precipitation")),
                    "ice": number(row.get("ice_accumulation")),
                    "precipType": str(row.get("condition") or "").lower(),
                    "source": series.get("source_label"), "sourceKind": series.get("source_kind", "weather_forecast")})
    return sorted(out, key=lambda row: parse_time(row["datetime"]))


def usable(entries):
    return any(row["temp"] is not None or row["precipCategory"] in (5, 6)
               or (row["ice"] is not None and row["ice"] > 0)
               or row["precipType"] in ("freezing_rain", "freezing_drizzle") for row in entries)


def choose_input(candidates, allow_fallback, now):
    """Prefer configured order; only use selected, usable alternate sources.

    Explicit nonzero SMHI categories retain priority. A dry/unspecified SMHI
    series may yield to a sufficiently complete Pirate dew-point/ice series.
    """
    series = [item for index, item in enumerate(candidates)
              if item and (index == 0 or allow_fallback)]
    valid = [(item, timeline_entries(item, now)) for item in series]
    valid = [(item, rows) for item, rows in valid if usable(rows)]
    if not valid:
        return None, []
    primary, rows = valid[0]
    if primary.get("provider_id") in SMHI and allow_fallback and not any(
            row["precipCategory"] is not None and row["precipCategory"] > 0 for row in rows):
        for other, alternative in valid[1:]:
            if other.get("provider_id") == "pirateweather" and sum(
                    row["temp"] is not None and (row["dew"] is not None or row["ice"] is not None)
                    for row in alternative) >= 6:
                return other, alternative
    return primary, rows


def assess_entry(row, preceding, road_temp, now):
    temp, dew = row["temp"], row["dew"]
    precip = row["precip"] if row["precip"] is not None else row.get("precipRate")
    probability = row["precipProbability"]
    category, kind = row["precipCategory"], row["precipType"]
    spread = temp - dew if temp is not None and dew is not None else None
    explicit_dry = category == 0
    wet_type = kind in WET and not explicit_dry
    liquid = category in (3, 4, 5, 6, 8, 9) or (category is None and kind in LIQUID)
    freezing = category in (5, 6) or kind in ("freezing_rain", "freezing_drizzle") and not explicit_dry
    positive = precip is not None and precip > 0
    likely = positive or wet_type or (probability is not None and probability >= 20 and not explicit_dry)
    strong = (precip is not None and precip >= 0.1) or (probability is not None and probability >= 50)
    ts = parse_time(row["datetime"])
    near = ts < now + timedelta(hours=3)
    prior_cold = sum(1 for other in preceding if other["temp"] is not None and other["temp"] <= 0
                     and timedelta(0) < ts - parse_time(other["datetime"]) <= timedelta(hours=4))
    risk, reason = None, "insufficient_data"
    if freezing:
        risk = 4 if strong else 3 if likely else 2
        reason = "freezing_drizzle" if category == 6 or kind == "freezing_drizzle" else "freezing_rain"
    elif row["ice"] is not None and row["ice"] > 0:
        risk, reason = 3, "ice_forecast"
    elif road_temp is not None and road_temp <= 0.5 and liquid and likely and near:
        risk, reason = 3, "road_surface_freezing"
    elif temp is not None:
        if prior_cold >= 2 and liquid and likely and temp <= 2.5:
            risk, reason = 3, "rain_after_freeze"
        elif temp <= 0.5 and (positive or wet_type):
            risk, reason = 3, "precip_freezing"
        elif temp <= 0:
            risk, reason = 2, "below_zero"
        elif temp <= 1.5 and (positive or (spread is not None and spread <= 1.5)):
            risk, reason = 2, "cold_humid"
        elif temp <= 3 and spread is not None and spread <= 1:
            risk, reason = 1, "near_dewpoint"
        elif temp > 3 or (spread is not None and (precip is not None or explicit_dry or wet_type)):
            # Near freezing, absent moisture data cannot establish no risk.
            risk, reason = 0, ""
    return dict(row, spread=spread, risk=risk, reason=reason)


def road_observation(raw, now):
    if not raw or raw.get("state") in (None, "unknown", "unavailable"):
        return None, "unavailable"
    status, _ = freshness(raw.get("updated"), now, (15, 60))
    temp = normalize("temperature", raw.get("state"), raw.get("attributes", {}).get("unit_of_measurement"))
    return (temp if status in ("fresh", "aging") else None), status if temp is not None else "unavailable"


def derive_frost(candidates, now, allow_fallback=True, road=None):
    """Return risk level, provenance and timeline. Missing never means zero."""
    chosen, rows = choose_input(candidates, allow_fallback, now)
    road_temp, road_status = road_observation(road, now)
    timeline = [assess_entry(row, rows[:index], road_temp, now) for index, row in enumerate(rows)]
    levels = [row["risk"] for row in timeline if row["risk"] is not None]
    unknown = sum(row["risk"] is None for row in timeline)
    level = max(levels) if levels else None
    if level == 0 and unknown:
        level = None
    def aggregate(key, fn):
        values = [row[key] for row in timeline if row[key] is not None]
        return fn(values) if values else None
    return {
        "schema_version": 1, "available": level is not None, "level": level,
        "active": level > 0 if level is not None else None,
        "first": next((row for row in timeline if row["risk"] is not None and row["risk"] > 0), None),
        "peak": next((row for row in timeline if level is not None and row["risk"] == level), None),
        "minTemp": aggregate("temp", min), "minSpread": aggregate("spread", min),
        "maxRain": aggregate("precip", max), "maxPrecipitationRate": aggregate("precipRate", max),
        "maxIce": aggregate("ice", max),
        "freezingHours": sum(row["reason"] in ("freezing_rain", "freezing_drizzle") for row in timeline),
        "roadTemp": road_temp, "roadTempEntity": road.get("entity_id") if road else None,
        "road_freshness": road_status, "timeline": timeline,
        "forecastSource": chosen.get("source_label") if chosen else None,
        "forecastSourceKind": chosen.get("source_kind", "weather_forecast") if chosen else None,
        "forecast_entity": chosen.get("source_entity") if chosen else None,
        "forecast_freshness": chosen.get("freshness") if chosen else None,
        "forecast_timestamp": chosen.get("timestamp") if chosen else None,
        "assessed_intervals": len(levels), "unknown_intervals": unknown,
        "forecast_intervals": len(timeline), "horizon_hours": 12,
        "method": "heuristic_v1",
    }
