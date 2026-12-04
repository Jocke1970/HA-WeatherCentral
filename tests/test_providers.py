"""Regression coverage for native SMHI Local supplemental sensor discovery."""
from types import SimpleNamespace
from datetime import datetime, timezone
import unittest

from custom_components.weathercentral.providers import discover, profile
from custom_components.weathercentral.core import snapshot


def entity(entity_id, key, *, config="local", device="home", platform="smhi_local",
           translation=None, disabled=None):
    return SimpleNamespace(entity_id=entity_id, unique_id=f"{config}_{key}",
                           config_entry_id=config, device_id=device,
                           platform=platform, translation_key=translation,
                           disabled_by=disabled)


class TestNativeSensors(unittest.TestCase):
    def setUp(self):
        self.weather = entity("weather.smhi_local", "weather")
        self.sensors = [
            entity("sensor.smhi_local_kanns_som", "feels_like"),
            entity("sensor.renamed_cloud", "cloud_cover_pct"),
            entity("sensor.renamed_rain", "precipitation_amount_mean"),
            entity("sensor.min_rain", "precipitation_amount_min"),
            entity("sensor.foreign_feels_like", "feels_like", config="other"),
            entity("sensor.other_device", "feels_like", device="other"),
            entity("sensor.disabled", "feels_like", disabled="user"),
            entity("sensor.actual_temp", "air_temperature"),
        ]

    def test_exact_native_keys_not_display_names(self):
        self.assertEqual(discover(self.weather, [self.weather, *self.sensors]), {
            "apparent_temperature": "sensor.smhi_local_kanns_som",
            "cloud_coverage": "sensor.renamed_cloud",
            "precipitation_rate": "sensor.renamed_rain",
        })

    def test_translation_and_native_key_do_not_duplicate_same_sensor(self):
        self.sensors[0].translation_key = "feels_like"
        self.assertIn("apparent_temperature", discover(self.weather, self.sensors))

    def test_ambiguity_fails_closed(self):
        self.assertNotIn("apparent_temperature", discover(self.weather, [
            *self.sensors, entity("sensor.duplicate", "feels_like")]))

    def test_other_platform_not_native(self):
        w = entity("weather.pirate", "weather", platform="pirateweather")
        s = entity("sensor.native", "feels_like", platform="pirateweather")
        self.assertEqual(discover(w, [w, s]), {})

    def test_no_device_requires_one_weather_entity(self):
        w = entity("weather.local", "weather", device=None)
        s = entity("sensor.native", "feels_like", device=None)
        self.assertEqual(discover(w, [w, s]), {"apparent_temperature": "sensor.native"})
        other = entity("weather.other", "other_weather", device=None)
        self.assertEqual(discover(w, [w, s, other]), {})

    def test_snapshot_primary_source_and_zero_precipitation_rate(self):
        now = datetime(2026, 12, 4, tzinfo=timezone.utc)
        pr = profile("smhi_local", "SMHI Local")
        mapping = discover(self.weather, [self.weather, *self.sensors])
        provider_sensors = {
            field: {"entity_id": eid, "state": value, "updated": now,
                    "attributes": {"unit_of_measurement": unit}, "profile": pr,
                    "label": pr["label"]}
            for field, eid in mapping.items()
            for value, unit in [{"apparent_temperature": ("-2.5", "°C"),
                                "cloud_coverage": ("99", "%"),
                                "precipitation_rate": ("0", "mm/h")}[field]]
        }
        primary = {"entity_id": self.weather.entity_id, "state": "cloudy",
                   "updated": now, "profile": pr, "provider_sensors": provider_sensors,
                   "attributes": {"temperature": 0.3, "temperature_unit": "°C"}}
        fallback = {"entity_id": "weather.pirateweather", "state": "cloudy",
                    "updated": now, "attributes": {"apparent_temperature": -5,
                    "temperature_unit": "°C", "cloud_coverage": 44}}
        readings = snapshot([primary, fallback], now)["readings"]
        for field, value in [("apparent_temperature", -2.5), ("cloud_coverage", 99),
                             ("precipitation_rate", 0)]:
            self.assertEqual(readings[field]["value"], value)
            self.assertEqual(readings[field]["source_entity"], mapping[field])
            self.assertEqual(readings[field]["fallback_level"], 0)
        self.assertIsNone(readings["precipitation"])
