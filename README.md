# HA-WeatherCentral

Provider-independent Home Assistant weather analysis backend. Companion dashboard: [HA-WeatherCentral-Card](https://github.com/Jocke1970/HA-WeatherCentral-Card).

**2026.12.0b3 — experimental beta. Preserve legacy backups and statistics during testing.**

## First milestone
- Configure one to three installed `weather.*` entities in priority order, with optional fallback and optional road-temperature sensor.
- Normalize current weather readings into a provider-independent snapshot, including source, timestamp, freshness and original unit. Missing data is not zero.
- Publish a snapshot sensor and update it on source state changes and every minute. Reconfigure from the integration menu.
- No external API or mandatory provider. Road-weather integrations such as Trafikverket are separate.

## Second milestone
- Hourly and daily forecast sensors use the HA weather forecast service every 15 minutes. Series are selected whole; failure retains explicitly stale cached data until it expires. Receipt time is distinguished from upstream model issuance.
- Identify known providers via HA entity registry integration domains, with model-family metadata. Discover supplemental SMHI Local/Pirate sensors with matching unambiguous registry translation keys in the same location. SMHI Local also supports exact native config-entry-prefixed unique IDs for feels-like temperature, cloud coverage and precipitation intensity. Runtime verification of installed sensors remains necessary; generic fallback is always available.
- Large snapshot and forecast attributes are excluded from recorder history. Historical comparison requires dedicated sensors later.

## Third milestone
- Optional per-field manual sensor and fallback, with configurable recovery grace for current readings (default 120 seconds).
- Pairwise comparison for selected sources, signed right minus left. Distinguish precipitation amount from rate; circular wind direction differences.
- Opt-in separate consensus: median of at least two distinct known model families; first usable reading per family in configured priority order. Unknown families do not vote. Model-family labels are provisional, not evidence of statistical independence or accuracy. No consensus for precipitation or direction. Manual overrides are not votes.

## Fourth milestone
- A dedicated `sensor.weathercentral_frost_risk` (default entity ID) reports 0–4 or unavailable, with a 12-hour risk timeline, reason codes, forecast provenance and optional road-temperature evidence.
- The risk rules preserve SMHI freezing rain/drizzle, frost thresholds and optional cold-road warning. Road readings older than 60 minutes are not used; the road measurement affects only the next three hours. Unknown input is not zero. Risk is a heuristic, not verified road safety or an official warning.
- Only selected forecast sources are used. Nonzero SMHI precipitation categories retain priority. Dry SMHI may fall back to a richer selected Pirate forecast if fallback is enabled. Registry-scoped legacy Pirate hourly sensor discovery is provisional and needs real HA verification; no hardcoded local entity IDs.
- Legacy external frost binary-sensor override and frontend wiring remain to be migrated. Dedicated comparison history and card migration are subsequent work. The data contract is provisional. No HA runtime validation yet.

## Development
Work on `dev`; promote to `beta` and then `main` only after verification. Do not remove legacy YAML or migrate dashboards yet.

Run `python -m unittest discover -s tests -v` and `python -m compileall -q custom_components tests`. CI checks the pure Python core, syntax and HA import/schema/entity smoke tests against Home Assistant Core 2026.11.3. Full integration setup and actual provider behavior still require testing in HA.

## Card contract (development)
The snapshot now supplies current condition and a same-entity derived dew point when safe. Daily forecast attributes include structured summary facts. The card can opt in to backend mode; legacy dashboards are unchanged. No runtime validation yet.

## Synchronized history (dev.6)
Six numeric measurement sensors per selected weather source (temperature, humidity, wind speed, gust, pressure, cloud coverage). Sample together on startup and each UTC quarter-hour. Missing, stale or unknown-freshness values are unavailable, never copied from another model. Preserve m/s and hPa by omitting device class; sampled_at and actual source provenance remain attributes. Registry identity is used for stable series IDs across source reorder. New entities do not inherit old statistics automatically. Keep legacy templates active until real HA testing, recorder verification and dashboard migration are complete. No database changes.

## Install the beta
In HACS add `https://github.com/Jocke1970/HA-WeatherCentral` as a custom Integration repository, enable pre-releases and select `2026.12.0b3`. Supported initial beta target: HA Core 2026.11.0 or later (CI target 2026.11.3). Restart HA, add WeatherCentral in Devices & services, choose one to three weather entities, optionally road temperature/consensus, and submit the optional overrides step. Install matching Card beta separately. Keep legacy YAML and statistics. See [migration checklist](https://github.com/Jocke1970/HA_Garaget/blob/dev/docs/weathercentral-migration.md). No full HA runtime or real-provider validation has been completed.

## Provider freshness (2026.12.0b3)
SMHI Local data_status is discovered by native registry identity. Current/stale/no_data (and legacy Swedish/English labels) are recognized. Successful forecast fetch time and TTL are evidence, not the last attempted fetch; stale readings may remain visible as stale when no fallback exists, while no_data excludes cached values. Missing status preserves existing timestamp policies. Forecast and frost use the same provider status, with frost rejecting stale inputs. Pirate hourly precipitation rates remain mm/h, distinct from interval amounts in mm. Runtime verification remains necessary; no assumption that SMHI's public weather service exposes raw precipitation categories.
