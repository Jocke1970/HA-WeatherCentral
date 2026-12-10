"""Publish independently usable frost risk from the hourly forecast coordinator."""
from datetime import timedelta

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import CONF_FALLBACK, CONF_ROAD
from .frost import derive_frost
from .forecast import parse_time
from .core import freshness
from .ha_sources import state_data, configured_source
from .provider_health import health_state


def frost_signal(entry_id):
    return f"weathercentral_{entry_id}_hourly_risk_inputs"


class FrostRisk(SensorEntity):
    _attr_name = "WeatherCentral Frost Risk"
    _attr_should_poll = False
    _attr_icon = "mdi:snowflake-alert"
    _unrecorded_attributes = frozenset({"timeline", "first", "peak"})

    def __init__(self, entry, hourly):
        self._attr_unique_id = f"{entry.entry_id}_frost_risk"
        self._entry_id = entry.entry_id
        self._hourly = hourly
        self._road = entry.data.get(CONF_ROAD)
        self._fallback = entry.data.get(CONF_FALLBACK, True)

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, frost_signal(self._entry_id), self._refresh))
        if self._road:
            self.async_on_remove(async_track_state_change_event(self.hass, [self._road], self._refresh))
        self.async_on_remove(async_track_time_interval(self.hass, self._refresh, timedelta(minutes=1)))
        self._refresh()

    @callback
    def _refresh(self, _event=None):
        now = dt_util.utcnow()
        candidates = []
        for series in self._hourly.risk_inputs:
            if series is None:
                candidates.append(None)
                continue
            item = dict(series)
            if item.get("provider_id") == "smhi_local":
                health = health_state(configured_source(self.hass, item["source_entity"]), now)
                if health in ("stale", "no_data"):
                    candidates.append(None)
                    continue
            status, _ = freshness(parse_time(item.get("timestamp")), now,
                                  item.get("freshness_policy", (90, 240)))
            item["freshness"] = "stale" if item.get("fetch_failed") or item.get("freshness") == "stale" else status
            candidates.append(item)
        data = derive_frost(candidates, now, self._fallback,
                            state_data(self.hass, self._road) if self._road else None)
        self._attr_native_value = data["level"]
        self._attr_available = data["available"]
        self._attr_extra_state_attributes = data
        self.async_write_ha_state()
