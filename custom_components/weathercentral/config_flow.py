"""Configuration from installed HA weather entities."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import entity_registry as er, selector

from .const import DOMAIN, SOURCE_KEYS, CONF_FALLBACK, CONF_ROAD


def schema(defaults):
    fields = {}
    for index, key in enumerate(SOURCE_KEYS):
        marker = vol.Required if index == 0 else vol.Optional
        kwargs = {"default": defaults[key]} if defaults.get(key) else {}
        fields[marker(key, **kwargs)] = selector.EntitySelector(
            selector.EntitySelectorConfig(domain="weather")
        )
    fields[vol.Optional(CONF_FALLBACK, default=defaults.get(CONF_FALLBACK, True))] = bool
    kwargs = {"default": defaults[CONF_ROAD]} if defaults.get(CONF_ROAD) else {}
    fields[vol.Optional(CONF_ROAD, **kwargs)] = selector.EntitySelector(
        selector.EntitySelectorConfig(domain="sensor", device_class="temperature")
    )
    return vol.Schema(fields)


class WeatherCentralConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Choose one to three sources in priority order."""

    VERSION = 1

    def _errors(self, data):
        sources = [data[k] for k in SOURCE_KEYS if data.get(k)]
        if len(set(sources)) != len(sources):
            return {"base": "duplicate_sources"}
        if not 1 <= len(sources) <= 3 or not data.get(SOURCE_KEYS[0]):
            return {"base": "invalid_source"}
        registry = er.async_get(self.hass)
        for key in (*SOURCE_KEYS, CONF_ROAD):
            entity_id = data.get(key)
            if not entity_id:
                continue
            domain = "sensor." if key == CONF_ROAD else "weather."
            if not entity_id.startswith(domain) or (
                self.hass.states.get(entity_id) is None and registry.async_get(entity_id) is None
            ):
                return {key: "invalid_source"}
        return {}

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors = self._errors(user_input) if user_input is not None else {}
        if user_input is not None and not errors:
            return self.async_create_entry(title="WeatherCentral", data=user_input)
        return self.async_show_form(step_id="user", data_schema=schema(user_input or {}), errors=errors)

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = self._errors(user_input) if user_input is not None else {}
        if user_input is not None and not errors:
            return self.async_update_reload_and_abort(entry, data=user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema(user_input if user_input is not None else entry.data),
            errors=errors,
        )
