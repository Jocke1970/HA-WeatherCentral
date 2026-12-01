# HA-WeatherCentral

Provider-independent Home Assistant weather analysis backend. Companion dashboard: [HA-WeatherCentral-Card](https://github.com/Jocke1970/HA-WeatherCentral-Card).

**Development only — not a release or a replacement for existing YAML yet.**

## First milestone
- Configure one to three installed `weather.*` entities in priority order, with optional fallback and optional road-temperature sensor.
- Normalize current weather readings into a provider-independent snapshot, including source, timestamp, freshness and original unit. Missing data is not zero.
- Publish a snapshot sensor and update it on source state changes and every minute. Reconfigure from the integration menu.
- No external API or mandatory provider. Road-weather integrations such as Trafikverket are separate.

Forecast series, provider-specific sensor discovery, manual parameter overrides, recovery grace, model-family-aware consensus, frost/ice calculations, comparison history and card migration are subsequent work. The snapshot is a provisional development contract, not yet the final card interface. Generic freshness is based on HA state update time, not necessarily model issuance.

## Development
Work on `dev`; promote to `beta` and then `main` only after verification. Do not remove legacy YAML or migrate dashboards yet.

Run `python -m unittest discover -s tests -v` and `python -m compileall -q custom_components tests`. CI currently checks the pure Python core and syntax; Home Assistant runtime tests remain to be added.
