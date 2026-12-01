"""Read configured HA states and registry metadata without external API calls."""
from homeassistant.helpers import entity_registry as er

from .forecast import parse_time
from .providers import discover, profile


def state_data(hass, entity_id):
    state = hass.states.get(entity_id)
    return {"entity_id": entity_id, "state": state.state if state else None,
            "label": state.name if state else entity_id,
            "attributes": dict(state.attributes) if state else {},
            "updated": state.last_updated if state else None}


def configured_source(hass, entity_id):
    registry = er.async_get(hass)
    entry = registry.async_get(entity_id)
    source = state_data(hass, entity_id)
    source["profile"] = profile(entry.platform if entry else None, source["label"])
    mapping = discover(entry, registry.entities.values())
    clock = mapping.pop("model_issued", None)
    if clock:
        source["issued"] = parse_time(state_data(hass, clock)["state"])
    source["provider_sensors"] = {}
    for field, sensor_id in mapping.items():
        sensor = state_data(hass, sensor_id)
        sensor["profile"] = source["profile"]
        sensor["label"] = source["profile"]["label"]
        if source.get("issued"):
            sensor["issued"] = source["issued"]
        source["provider_sensors"][field] = sensor
    return source
