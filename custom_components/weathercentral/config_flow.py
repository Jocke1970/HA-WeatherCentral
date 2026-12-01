"""Configuration from installed HA weather entities."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import entity_registry as er, selector

from .const import DOMAIN, SOURCE_KEYS, CONF_FALLBACK, CONF_ROAD, CONF_CONSENSUS, CONF_RECOVERY
from .core import FIELDS


def schema(defaults):
    fields = {}
    for index, key in enumerate(SOURCE_KEYS):
        marker = vol.Required if index == 0 else vol.Optional
        kwargs = {"default": defaults[key]} if index == 0 and defaults.get(key) else {}
        fields[marker(key, **kwargs)] = selector.EntitySelector(
            selector.EntitySelectorConfig(domain="weather")
        )
    fields[vol.Optional(CONF_FALLBACK, default=defaults.get(CONF_FALLBACK, True))] = bool
    kwargs = {}
    fields[vol.Optional(CONF_ROAD, **kwargs)] = selector.EntitySelector(
        selector.EntitySelectorConfig(domain="sensor", device_class="temperature")
    )
    fields[vol.Optional(CONF_CONSENSUS, default=defaults.get(CONF_CONSENSUS, False))] = bool
    fields[vol.Optional(CONF_RECOVERY, default=defaults.get(CONF_RECOVERY, 120))] = vol.All(vol.Coerce(int), vol.Range(min=0, max=1800))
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
            registered = registry.async_get(entity_id)
            if (registered and registered.platform == DOMAIN) or not entity_id.startswith(domain) or (
                self.hass.states.get(entity_id) is None and registry.async_get(entity_id) is None
            ):
                return {key: "invalid_source"}
        return {}

    def _override_schema(self, defaults):
        fields = {}
        for field in FIELDS:
            for role in ("primary", "fallback"):
                key = f"override_{field}_{role}"
                fields[vol.Optional(key)] = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", exclude_entities=[e.entity_id for e in er.async_get(self.hass).entities.values() if e.platform == DOMAIN]))
        return self.add_suggested_values_to_schema(vol.Schema(fields), defaults)

    async def async_step_overrides(self, user_input=None):
        errors = {}
        if user_input is not None:
            registry = er.async_get(self.hass)
            for key, entity_id in user_input.items():
                item = registry.async_get(entity_id)
                if (not entity_id.startswith("sensor.") or (item and item.platform == DOMAIN)
                        or (item is None and self.hass.states.get(entity_id) is None)):
                    errors[key] = "invalid_source"
            if not errors:
                data = dict(self._pending, **user_input)
                if self.source == "reconfigure":
                    return self.async_update_reload_and_abort(self._get_reconfigure_entry(), data=data)
                return self.async_create_entry(title="WeatherCentral", data=data)
        defaults = user_input if user_input is not None else getattr(self, "_override_defaults", {})
        return self.async_show_form(step_id="overrides", data_schema=self._override_schema(defaults), errors=errors)

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors = self._errors(user_input) if user_input is not None else {}
        if user_input is not None and not errors:
            self._pending = user_input
            self._override_defaults = {}
            return await self.async_step_overrides()
        return self.async_show_form(step_id="user", data_schema=self.add_suggested_values_to_schema(schema(user_input or {}), user_input or {}), errors=errors)

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = self._errors(user_input) if user_input is not None else {}
        if user_input is not None and not errors:
            self._pending = user_input
            self._override_defaults = {k: v for k, v in entry.data.items() if k.startswith("override_")}
            return await self.async_step_overrides()
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(schema(user_input if user_input is not None else entry.data), user_input if user_input is not None else entry.data),
            errors=errors,
        )
