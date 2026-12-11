# Changelog

## 2026.12.0b3

- Discover SMHI Local's native data-status sensor via scoped registry identity.
- Support current, stale and no_data, including older Swedish and English status labels.
- Use last successful fetch and TTL evidence for current readings, forecasts and frost risk. Stale data yields to usable fallbacks; no_data excludes cached readings.
- Expose optional provider health metadata for diagnostics; older or missing status sensors retain the previous timestamp policies.
- Distinguish Pirate Weather hourly precipitation intensity (mm/h) from interval precipitation (mm) in frost metrics.
- Seven new regression tests, including no-data exclusion, cache age and forecast/frost semantics.
- Compatible with WeatherCentral Card 2026.12.0b6. Live-provider verification, detailed SMHI precipitation categories and disabled water/ice presentation remain outstanding.

## 2026.12.0b2

- Discover SMHI Local's native feels-like temperature, cloud coverage and precipitation intensity sensors using exact config-entry-prefixed registry unique IDs, even when translation keys are missing or entity IDs have been renamed.
- Preserve same-device/config-entry scope, disabled-entity filtering, ambiguity checks, source provenance and existing fallback behavior.
- Keep precipitation intensity (mm/h) distinct from accumulated precipitation (mm), including valid zero values.
- Six new regression tests covering native discovery, renamed sensors, ambiguity, location isolation, provider scope and primary-source selection.
- Compatible with WeatherCentral Card 2026.12.0b4; no card configuration changes required.
- Actual installed sensor values and source selection still require HA runtime verification.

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
