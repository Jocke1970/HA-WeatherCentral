"""Forecast selection and registry matching regression tests."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest

from custom_components.weathercentral.forecast import normalize_entry, normalize_series, describe_series, select_series
from custom_components.weathercentral.providers import profile, discover
from custom_components.weathercentral.core import snapshot

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
UNITS = {"temperature_unit": "°F", "wind_speed_unit": "km/h", "precipitation_unit": "in"}


class ForecastTest(unittest.TestCase):
    def test_normalization(self):
        item = normalize_entry({"datetime": NOW.isoformat(), "temperature": 50,
                                "wind_speed": 18, "precipitation": 1, "pcat": 5}, UNITS)
        self.assertEqual(item["temperature"], 10)
        self.assertEqual(item["wind_speed"], 5)
        self.assertEqual(item["precipitation"], 25.4)
        self.assertEqual(item["precipitation_category"], 5)
        self.assertIsNone(item["humidity"])

    def test_missing_and_zero(self):
        item = normalize_entry({"datetime": NOW.isoformat(), "pcat": 0, "precipitation": 0}, UNITS)
        self.assertEqual(item["precipitation_category"], 0)
        self.assertEqual(item["precipitation"], 0)
        self.assertIsNone(normalize_entry({"datetime": "not a date", "temperature": 32}, UNITS))
        self.assertIsNone(normalize_entry({"datetime": NOW.isoformat(), "temperature": 32}, {}))

    def test_selection_whole_series(self):
        a = {"forecast": [{"temperature": 1}], "freshness": "stale"}
        b = {"forecast": [{"temperature": 2}, {"temperature": 3}], "freshness": "fresh"}
        self.assertEqual(select_series([a, b])["forecast"], b["forecast"])
        self.assertEqual(select_series([a, b], False)["forecast"], a["forecast"])
        self.assertIsNone(select_series([None, b], False))
        self.assertEqual(select_series([None, b])["fallback_level"], 1)

    def test_failed_or_expired(self):
        source = {"entity_id": "weather.renamed", "profile": profile("smhi_local", "renamed")}
        entries = normalize_series([{"datetime": NOW.isoformat(), "temperature": 32}], UNITS)
        stored = {"forecast": entries, "received": NOW, "issued": NOW - timedelta(hours=7)}
        self.assertEqual(describe_series(stored, source, "hourly", NOW)["freshness"], "stale")
        stored["issued"] = None
        result = describe_series(stored, source, "hourly", NOW, True)
        self.assertEqual(result["freshness"], "stale")
        self.assertEqual(result["timestamp_basis"], "service_received")
        self.assertEqual(describe_series(stored, source, "hourly", NOW + timedelta(hours=2))["forecast"], [])

    def test_sort_dedupe(self):
        entries = [{"datetime": (NOW + timedelta(hours=h)).isoformat(), "temperature": h}
                   for h in (2, 1, 2)]
        out = normalize_series(entries, UNITS)
        self.assertEqual(len(out), 2)
        self.assertLess(out[0]["datetime"], out[1]["datetime"])


class RegistryTest(unittest.TestCase):
    def entry(self, entity_id, key=None, config="a", device="d", platform="smhi_local"):
        return SimpleNamespace(entity_id=entity_id, translation_key=key,
                               config_entry_id=config, device_id=device,
                               platform=platform, disabled_by=None)

    def test_model_family_and_generic(self):
        self.assertEqual(profile("smhi", "x")["model_family"], profile("smhi_local", "y")["model_family"])
        self.assertIsNone(profile("new_provider", "custom")["model_family"])

    def test_discovery_renamed_and_scoped(self):
        weather = self.entry("weather.renamed")
        sensor = self.entry("sensor.any_name", "temperature")
        wrong = self.entry("sensor.other_location", "temperature", config="b")
        self.assertEqual(discover(weather, [weather, sensor, wrong]), {"temperature": "sensor.any_name"})
        duplicate = self.entry("sensor.duplicate", "temperature")
        self.assertEqual(discover(weather, [weather, sensor, duplicate]), {})

    def test_provider_sensor_preferred(self):
        source = {"entity_id": "weather.a", "state": "cloudy", "updated": NOW,
                  "attributes": {"temperature": 4, "temperature_unit": "°C"},
                  "provider_sensors": {"temperature": {"entity_id": "sensor.a", "state": "3",
                      "updated": NOW, "attributes": {"unit_of_measurement": "°C"}}}}
        self.assertEqual(snapshot([source], NOW)["readings"]["temperature"]["source_entity"], "sensor.a")
