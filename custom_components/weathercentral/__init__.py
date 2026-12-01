"""WeatherCentral integration lifecycle."""


async def async_setup_entry(hass, entry):
    """Set up configured sensors."""
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
    return True


async def async_unload_entry(hass, entry):
    """Unload configured sensors."""
    return await hass.config_entries.async_unload_platforms(entry, ["sensor"])
