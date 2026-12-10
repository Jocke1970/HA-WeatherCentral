"""Forecast entities updated independently of dashboard subscriptions."""
import asyncio
from datetime import timedelta
import logging

from homeassistant.components.sensor import SensorEntity
from homeassistant.components.weather import WeatherEntityFeature
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util

from .const import SOURCE_KEYS, CONF_FALLBACK
from .forecast import normalize_series, describe_series, select_series, summary_facts
from .ha_sources import configured_source
from .provider_health import health_state
from .frost_sensor import frost_signal
from .pirate_hourly import legacy_hourly_series

_LOGGER = logging.getLogger(__name__)
FEATURES = {"hourly": WeatherEntityFeature.FORECAST_HOURLY,
            "daily": WeatherEntityFeature.FORECAST_DAILY}


class WeatherForecast(SensorEntity):
    _attr_should_poll = False
    _attr_icon = "mdi:weather-partly-cloudy"
    _unrecorded_attributes = frozenset({"forecast", "per_source", "selected"})

    def __init__(self, entry, kind):
        self._kind = kind
        self._entry_id = entry.entry_id
        self.risk_inputs = []
        self._attr_name = f"WeatherCentral {kind.title()} Forecast"
        self._attr_unique_id = f"{entry.entry_id}_forecast_{kind}"
        self._sources = [entry.data[key] for key in SOURCE_KEYS if entry.data.get(key)]
        self._fallback = entry.data.get(CONF_FALLBACK, True)
        self._cache = {}
        self._lock = asyncio.Lock()

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_track_time_interval(
            self.hass, self._refresh, timedelta(minutes=15)))
        task = self.hass.async_create_task(self._refresh())
        self.async_on_remove(task.cancel)

    async def _fetch(self, source):
        entity_id = source["entity_id"]
        features = source["attributes"].get("supported_features", 0)
        if (source["state"] in (None, "unknown", "unavailable")
                or health_state(source, dt_util.utcnow()) in ("stale", "no_data")
                or not features & FEATURES[self._kind]):
            return None
        try:
            async with asyncio.timeout(20):
                response = await self.hass.services.async_call(
                    "weather", "get_forecasts",
                    {"entity_id": entity_id, "type": self._kind},
                    blocking=True, return_response=True,
                )
            entries = normalize_series((response or {}).get(entity_id, {}).get("forecast"),
                                       source["attributes"])
            if entries:
                return {"forecast": entries, "received": dt_util.utcnow(),
                        "issued": source.get("issued"),
                        "provider_last_success": (source.get("provider_health") or {}).get("last_success_at")}
        except Exception as exc:
            _LOGGER.debug("Forecast unavailable for %s (%s): %s", entity_id, self._kind, exc)
        return None

    async def _refresh(self, _now=None):
        if self._lock.locked():
            return
        async with self._lock:
            sources = [configured_source(self.hass, entity_id) for entity_id in self._sources]
            fetched = await asyncio.gather(*(self._fetch(source) for source in sources))
            now = dt_util.utcnow()
            candidates = []
            for source, fresh in zip(sources, fetched):
                entity_id = source["entity_id"]
                if health_state(source, now) == "no_data":
                    self._cache.pop(entity_id, None)
                    candidates.append(None)
                    continue
                if fresh is not None:
                    self._cache[entity_id] = fresh
                stored = self._cache.get(entity_id)
                candidates.append(describe_series(stored, source, self._kind, now, fresh is None)
                                  if stored is not None else None)
            selected = select_series(candidates, self._fallback)
            self._attr_native_value = selected["source_entity"] if selected else None
            self._attr_extra_state_attributes = {
                "schema_version": 1, "type": self._kind,
                "selected": selected, "forecast": selected["forecast"] if selected else [],
                "summary_facts": summary_facts(selected) if self._kind == "daily" else None,
                "per_source": dict(zip(self._sources, candidates)),
            }
            if self._kind == "hourly":
                self.risk_inputs = [legacy_hourly_series(self.hass, source, now, candidate) or candidate
                                    for source, candidate in zip(sources, candidates)]
                async_dispatcher_send(self.hass, frost_signal(self._entry_id))
            self.async_write_ha_state()
