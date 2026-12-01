"""Regression coverage for current weather normalization and fallback."""
from datetime import datetime, timedelta, timezone
import unittest

from custom_components.weathercentral.core import normalize, snapshot

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def source(name, temp=None, age=0, state="cloudy", unit="°C", **attrs):
    return {"entity_id": "weather." + name, "state": state,
            "updated": NOW - timedelta(minutes=age),
            "attributes": {"temperature": temp, "temperature_unit": unit, **attrs}}


class TestWeatherCore(unittest.TestCase):
    def test_missing_is_not_zero(self):
        for value in (None, "unknown", "unavailable", "", float("nan"), float("inf"), True):
            self.assertIsNone(normalize("temperature", value, "°C"))
        self.assertEqual(normalize("temperature", 0, "°C"), 0)
        self.assertIsNone(normalize("temperature", 12, None))

    def test_units(self):
        self.assertAlmostEqual(normalize("temperature", 32, "°F"), 0)
        self.assertAlmostEqual(normalize("wind_speed", 36, "km/h"), 10)
        self.assertAlmostEqual(normalize("pressure", 101325, "Pa"), 1013.25)
        self.assertIsNone(normalize("humidity", 101, "%"))
        self.assertIsNone(normalize("wind_speed", -1, "m/s"))

    def test_one_source(self):
        out = snapshot([source("a", 0)], NOW)
        self.assertEqual(out["readings"]["temperature"]["value"], 0)
        self.assertIsNone(out["readings"]["humidity"])
        self.assertEqual(out["usable_source_count"], 1)

    def test_three_sources_priority(self):
        out = snapshot([source("a"), source("b", 2), source("c", 3)], NOW)
        item = out["readings"]["temperature"]
        self.assertEqual(item["source_entity"], "weather.b")
        self.assertEqual(item["fallback_level"], 1)
        self.assertEqual(len(out["per_source"]), 3)

    def test_fallback_disabled(self):
        out = snapshot([source("a"), source("b", 2)], NOW, False)
        self.assertIsNone(out["readings"]["temperature"])
        self.assertEqual(out["per_source"]["weather.b"]["temperature"]["value"], 2)

    def test_stale_and_unavailable(self):
        out = snapshot([source("a", 1, age=121), source("b", 2)], NOW)
        self.assertEqual(out["readings"]["temperature"]["value"], 2)
        out = snapshot([source("a", 1, age=121), source("b", 2, state="unavailable")], NOW)
        self.assertEqual(out["readings"]["temperature"]["freshness"], "stale")
        self.assertEqual(out["usable_source_count"], 0)

    def test_road_optional_and_zero(self):
        self.assertIsNone(snapshot([source("a", 1)], NOW)["road_temperature"])
        road = {"entity_id": "sensor.road", "state": "0", "updated": NOW,
                "attributes": {"unit_of_measurement": "°C"}}
        out = snapshot([source("a", 1)], NOW, road=road)
        self.assertEqual(out["road_temperature"]["value"], 0)
        self.assertEqual(out["source_order"], ["weather.a"])

    def test_per_field_provenance(self):
        out = snapshot([source("a", 0), source("b", 2, humidity=75)], NOW)
        self.assertEqual(out["readings"]["temperature"]["source_entity"], "weather.a")
        self.assertEqual(out["readings"]["humidity"]["source_entity"], "weather.b")
