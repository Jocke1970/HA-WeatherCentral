"""Current weather snapshot; no direct calls to external providers."""
from datetime import timedelta
from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import SOURCE_KEYS, CONF_FALLBACK, CONF_ROAD
from .core import snapshot
from .ha_sources import configured_source, state_data
from .forecast_sensor import WeatherForecast


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([WeatherSnapshot(entry), WeatherForecast(entry, "hourly"), WeatherForecast(entry, "daily")])


class WeatherSnapshot(SensorEntity):
    _attr_name = "WeatherCentral Snapshot"
    _attr_should_poll = False
    _attr_icon = "mdi:weather-partly-cloudy"
    _unrecorded_attributes = frozenset({"readings", "per_source", "providers", "road_temperature"})

    def __init__(self, entry):
        self._attr_unique_id = f"{entry.entry_id}_snapshot"
        self._sources = [entry.data[key] for key in SOURCE_KEYS if entry.data.get(key)]
        self._road = entry.data.get(CONF_ROAD)
        self._fallback = entry.data.get(CONF_FALLBACK, True)

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        ids = self._sources + ([self._road] if self._road else [])
        self.async_on_remove(async_track_state_change_event(self.hass, ids, self._refresh))
        self.async_on_remove(async_track_time_interval(self.hass, self._refresh, timedelta(minutes=1)))
        self._refresh()

    @callback
    def _refresh(self, _event=None):
        data = snapshot(
            [configured_source(self.hass, entity_id) for entity_id in self._sources],
            dt_util.utcnow(), self._fallback,
            state_data(self.hass, self._road) if self._road else None,
        )
        self._attr_native_value = data["usable_source_count"]
        self._attr_extra_state_attributes = data
        self.async_write_ha_state()
