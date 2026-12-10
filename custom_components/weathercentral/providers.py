"""Registry-based provider identification and conservative sensor discovery."""

# Integration domains, not editable weather entity IDs.
PROFILES = {
    "smhi_local": ("SMHI Local", "smhi_snow1g", 20, 90, 180, 360),
    "smhi": ("SMHI Core", "smhi_snow1g", 45, 150, 90, 240),
    "pirateweather": ("Pirate Weather", "pirateweather", 35, 120, 90, 240),
    "met": ("MET Norway", "met", 35, 120, 90, 240),
    "open_meteo": ("Open-Meteo", "open_meteo", 45, 150, 90, 240),
    "openweathermap": ("OpenWeatherMap", "openweathermap", 45, 150, 90, 240),
}

# Exact registry translation keys; never infer from a renamed entity ID.
SENSOR_KEYS = {
    "temperature": ("temperature", "temperatur"),
    "apparent_temperature": ("apparent_temperature", "feels_like", "kanns_som"),
    "dew_point": ("dew_point",),
    "humidity": ("humidity", "luftfuktighet"),
    "cloud_coverage": ("cloud_coverage", "molnmangd"),
    "wind_speed": ("wind_speed", "vindhastighet"),
    "wind_gust": ("wind_gust", "wind_gust_speed", "vindby"),
    "pressure": ("pressure", "lufttryck"),
    "wind_bearing": ("wind_bearing", "wind_direction", "vindriktning"),
    "precipitation_rate": ("precip_intensity", "precipitation_rate"),
    "visibility": ("visibility", "sikt"),
    "model_issued": ("forecast_created", "forecast_issued", "prognos_skapad"),
}


# SMHI Local's native sensor.py sets unique_id = entry_id + "_" + key,
# but does not set a translation_key. Use exact native keys only for the
# supplemental current metrics and status; leave other source preferences intact.
SMHI_LOCAL_NATIVE_KEYS = {
    "feels_like": "apparent_temperature",
    "cloud_cover_pct": "cloud_coverage",
    "precipitation_amount_mean": "precipitation_rate",
    "data_status": "provider_health",
}


def profile(platform, label):
    """Unknown integrations still work with standard HA attributes."""
    known = PROFILES.get(platform)
    if known is None:
        return {"id": platform or "generic", "label": label,
                "model_family": None, "current_policy": (45, 120),
                "forecast_policy": (90, 240)}
    name, family, green, yellow, fgreen, fyellow = known
    return {"id": platform, "label": name, "model_family": family,
            "current_policy": (green, yellow), "forecast_policy": (fgreen, fyellow)}


def discover(weather, entries):
    """Match unambiguous enabled sensors belonging to the same location.

    With no shared device, require a single weather entity in the config entry.
    SMHI Local also supports documented config-entry-prefixed native keys.
    Ambiguous candidates deliberately yield no mapping.
    """
    if not weather or not weather.config_entry_id:
        return {}
    if weather.platform not in ("smhi_local", "pirateweather"):
        return {}
    related = [e for e in entries if e.config_entry_id == weather.config_entry_id
               and e.platform == weather.platform and not e.disabled_by]
    weather_count = sum(e.entity_id.startswith("weather.") for e in related)
    matches = {}
    for entry in related:
        if not entry.entity_id.startswith("sensor."):
            continue
        if weather.device_id:
            if entry.device_id != weather.device_id:
                continue
        elif weather_count != 1:
            continue
        fields = {field for field, keys in SENSOR_KEYS.items()
                  if entry.translation_key in keys}
        if weather.platform == "smhi_local":
            prefix = f"{weather.config_entry_id}_"
            unique_id = getattr(entry, "unique_id", None)
            if entry.translation_key == "data_status":
                fields.add("provider_health")
            if isinstance(unique_id, str) and unique_id.startswith(prefix):
                field = SMHI_LOCAL_NATIVE_KEYS.get(unique_id[len(prefix):])
                if field:
                    fields.add(field)
        for field in fields:
            matches.setdefault(field, []).append(entry.entity_id)
    return {field: ids[0] for field, ids in matches.items() if len(ids) == 1}
