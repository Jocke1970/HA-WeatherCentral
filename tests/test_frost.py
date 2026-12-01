"""Parity and missing-data regressions for Frost & ice."""
from datetime import datetime, timedelta, timezone
import unittest

from custom_components.weathercentral.frost import derive_frost
from custom_components.weathercentral.forecast import normalize_entry

NOW = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)


def row(hour=0, **kwargs):
    return dict(datetime=(NOW + timedelta(hours=hour)).isoformat(), **kwargs)


def series(provider, rows, status="fresh"):
    return {"provider_id": provider, "source_label": provider,
            "source_entity": "weather." + provider, "forecast": rows, "freshness": status}


def road(value, age=0):
    return {"entity_id": "sensor.road", "state": str(value),
            "attributes": {"unit_of_measurement": "°C"},
            "updated": NOW - timedelta(minutes=age)}


class FrostTest(unittest.TestCase):
    def risk(self, *rows, provider="smhi_local", **kwargs):
        return derive_frost([series(provider, list(rows))], NOW, **kwargs)

    def test_unknown_not_zero(self):
        self.assertIsNone(derive_frost([], NOW)["level"])
        self.assertIsNone(self.risk(row(temperature=1))["level"])
        self.assertIsNone(self.risk(row(temperature=None, precipitation=0))["level"])
        self.assertEqual(self.risk(row(temperature=4, precipitation=0))["level"], 0)

    def test_original_thresholds(self):
        self.assertEqual(self.risk(row(temperature=0.2, precipitation=0.5))["level"], 3)
        result = self.risk(row(temperature=1, dew_point=1, precipitation=0))
        self.assertEqual(result["level"], 2)
        self.assertEqual(result["minSpread"], 0)
        self.assertEqual(result["first"]["reason"], "cold_humid")
        self.assertEqual(self.risk(row(temperature=2.5, dew_point=2, precipitation=0))["level"], 1)

    def test_freezing_categories(self):
        for category, reason in [(5, "freezing_rain"), (6, "freezing_drizzle")]:
            result = self.risk(row(temperature=1.2, precipitation=0.2,
                                   precipitation_probability=60, precipitation_category=category))
            self.assertEqual(result["level"], 4)
            self.assertEqual(result["first"]["reason"], reason)
            self.assertEqual(result["freezingHours"], 1)
        self.assertEqual(self.risk(row(precipitation_category=5, precipitation_probability=80))["level"], 4)
        self.assertNotEqual(self.risk(row(temperature=4, precipitation_category=5, precipitation=1),
                                     provider="generic")["level"], 4)

    def test_dry_fallback_only_selected_and_enabled(self):
        pirate = series("pirateweather", [row(h, temperature=1, dew_point=1, precipitation=0) for h in range(1, 7)])
        dry = series("smhi_local", [row(temperature=4, precipitation=0, precipitation_category=0)])
        frozen = series("smhi_local", [row(temperature=1, precipitation=0.2, precipitation_category=5)])
        self.assertEqual(derive_frost([dry, pirate], NOW)["forecastSource"], "pirateweather")
        self.assertEqual(derive_frost([dry, pirate], NOW)["level"], 2)
        self.assertEqual(derive_frost([dry, pirate], NOW, False)["level"], 0)
        self.assertEqual(derive_frost([frozen, pirate], NOW)["level"], 4)
        self.assertEqual(derive_frost([dry], NOW)["level"], 0)
        self.assertEqual(derive_frost([dry, dict(pirate, freshness="stale")], NOW)["level"], 0)

    def test_road_cold_rain_and_stale(self):
        rain = row(temperature=1.5, precipitation=0.2, precipitation_category=3)
        result = self.risk(rain, road=road(-0.4))
        self.assertEqual(result["level"], 3)
        self.assertEqual(result["first"]["reason"], "road_surface_freezing")
        self.assertEqual(result["roadTemp"], -0.4)
        self.assertEqual(result["roadTempEntity"], "sensor.road")
        self.assertEqual(self.risk(rain, road=road(-0.4, 61))["level"], 2)
        self.assertEqual(self.risk(row(5, temperature=1.5, precipitation=0.2, precipitation_category=3),
                                   road=road(-0.4))["level"], 2)
        self.assertEqual(self.risk(row(temperature=2, condition="rainy", precipitation=0.2),
                                   provider="generic", road=road(0))["level"], 3)

    def test_rain_after_freeze(self):
        result = self.risk(row(0, temperature=-1), row(1, temperature=-2),
                           row(2, temperature=2, precipitation=0.3, precipitation_category=3))
        self.assertEqual(result["level"], 3)
        self.assertEqual(result["peak"]["reason"], "rain_after_freeze")

    def test_window_and_stale(self):
        self.assertIsNone(self.risk(row(12, temperature=-10))["level"])
        self.assertIsNone(derive_frost([series("smhi_local", [row(temperature=-5)], "stale")], NOW)["level"])

    def test_ice_and_missing_amount(self):
        entry = normalize_entry(row(temperature=2, ice_accumulation=0.2),
                                {"temperature_unit": "°C", "precipitation_unit": "mm"})
        self.assertEqual(entry["ice_accumulation"], 0.2)
        self.assertIsNone(entry["precipitation"])
        self.assertEqual(self.risk(entry, provider="pirateweather")["level"], 3)
