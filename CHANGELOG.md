# Changelog

## 2026.12.0b1

First experimental beta, intended for parallel HA testing with the matching WeatherCentral Card.

- One to three selectable installed weather integrations; no mandatory provider.
- Current weather, source provenance, normalization, optional sensor overrides and recovery grace.
- Whole hourly/daily forecasts, explicit opt-in consensus, model-family deduplication and comparisons.
- Twelve-hour frost/ice risk with optional road temperature; unknown is not zero.
- Quarter-hour per-source measurement sensors for Recorder and long-term statistics.
- Versioned snapshot and forecast data contract for the card.
- HA import/schema/entity smoke tests; full runtime, provider-specific discovery, and historical Recorder verification remain outstanding.

Do not remove legacy YAML, cards, or statistics during this beta. Trafikverket is separate.
