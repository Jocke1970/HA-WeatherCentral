"""Quarter-hour history sensors; one sample shared by all selected providers."""
from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_utc_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, CoordinatorEntity
from homeassistant.util import dt as dt_util
import logging

from .const import SOURCE_KEYS
from .core import snapshot, FIELDS
from .ha_sources import configured_source
from .history import HISTORY_FIELDS, sample_history

_LOGGER = logging.getLogger(__name__)


def setup_history(hass, entry):
    sources = [entry.data[key] for key in SOURCE_KEYS if entry.data.get(key)]
    registry = er.async_get(hass)
    coordinator = DataUpdateCoordinator(hass, _LOGGER, name="WeatherCentral history")

    @callback
    def refresh(_now=None):
        now = dt_util.utcnow()
        data = snapshot([configured_source(hass, source) for source in sources], now)
        coordinator.async_set_updated_data(sample_history(data, now))

    # First sample is taken immediately; all subsequent samples share UTC quarter-hours.
    refresh()
    entry.async_on_unload(async_track_utc_time_change(hass, refresh, minute=[0, 15, 30, 45], second=0))
    entities = []
    for source in sources:
        reg = registry.async_get(source)
        # Registry identity survives entity renames and source-priority changes.
        identity = reg.id if reg else source
        label = source.split(".", 1)[-1].replace("_", " ")
        for field in HISTORY_FIELDS:
            entities.append(HistoryMetric(coordinator, entry.entry_id, identity, source, label, field))
    return entities


class HistoryMetric(CoordinatorEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_should_poll = False

    def __init__(self, coordinator, entry_id, identity, source, label, field):
        super().__init__(coordinator)
        self._key = (source, field)
        self._attr_unique_id = f"{entry_id}_history_{identity}_{field}"
        self._attr_name = f"WeatherCentral history {label} {field.replace('_', ' ')}"
        self._attr_native_unit_of_measurement = FIELDS[field][1]
        # No device class: prevent HA converting the canonical comparison units.

    @property
    def native_value(self):
        return (self.coordinator.data or {}).get(self._key, {}).get("value")

    @property
    def available(self):
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self):
        sample = (self.coordinator.data or {}).get(self._key, {})
        return {key: value for key, value in sample.items() if key not in ("value", "unit")}
