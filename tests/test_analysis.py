"""Regression tests for manual priority, recovery and separate consensus."""
from datetime import datetime, timedelta, timezone
import unittest

from custom_components.weathercentral.analysis import Recovery
from custom_components.weathercentral.core import snapshot, normalize
from custom_components.weathercentral.providers import profile

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def source(name, value, platform="smhi", now=NOW, age=0, **attrs):
    return {"entity_id": "weather." + name, "state": "cloudy",
            "attributes": {"temperature": value, "temperature_unit": "°C", **attrs},
            "updated": now - timedelta(minutes=age), "profile": profile(platform, name)}


def manual(value, age=0, unit="°C"):
    return {"entity_id": "sensor.manual", "state": value,
            "updated": NOW - timedelta(minutes=age), "attributes": {"unit_of_measurement": unit}}


class AnalysisTest(unittest.TestCase):
    def test_manual_priority_and_stale(self):
        sources = [source("a", 3)]
        overrides = {"temperature": {"primary": manual("0")}}
        self.assertEqual(snapshot(sources, NOW, overrides=overrides)["readings"]["temperature"]["value"], 0)
        overrides["temperature"]["primary"] = manual("5", age=500)
        self.assertEqual(snapshot(sources, NOW, overrides=overrides)["readings"]["temperature"]["value"], 3)
        overrides["temperature"]["primary"] = manual("5", unit="mm")
        self.assertEqual(snapshot(sources, NOW, overrides=overrides)["readings"]["temperature"]["value"], 3)

    def test_recovery_and_immediate_failure(self):
        recovery = Recovery(120)
        def resolve(t, primary):
            now = NOW + timedelta(seconds=t)
            return snapshot([source("a", primary, now=now), source("b", 7, "met", now=now)],
                            now, recovery=recovery)["readings"]["temperature"]["value"]
        self.assertEqual(resolve(0, None), 7)
        self.assertEqual(resolve(10, 4), 7)
        self.assertEqual(resolve(129, 4), 7)
        self.assertEqual(resolve(130, 4), 4)
        self.assertEqual(resolve(131, None), 7)
        self.assertEqual(resolve(132, 4), 7)

    def test_consensus_explicit_and_deduplicated(self):
        sources = [source("a", 2, "smhi_local"), source("b", 20, "smhi"), source("c", 6, "met")]
        self.assertFalse(snapshot(sources, NOW)["consensus"]["enabled"])
        out = snapshot(sources, NOW, consensus_enabled=True)
        self.assertEqual(out["readings"]["temperature"]["value"], 2)
        value = out["consensus"]["readings"]["temperature"]
        self.assertEqual(value["value"], 4)
        self.assertEqual(value["model_family_count"], 2)
        self.assertEqual(value["spread"], 4)
        self.assertEqual(snapshot(sources[:2], NOW, consensus_enabled=True)["consensus"]["readings"], {})

    def test_unknown_stale_excluded(self):
        sources = [source("a", 2), source("b", 5, "unidentified"), source("c", 8, "met", age=500)]
        self.assertEqual(snapshot(sources, NOW, consensus_enabled=True)["consensus"]["readings"], {})

    def test_pairwise_comparison(self):
        sources = [source("a", 4, wind_bearing=350), source("b", 1, "met", wind_bearing=10)]
        out = snapshot(sources, NOW, False)
        differences = out["comparison"][0]["differences"]
        self.assertEqual(differences["temperature"]["difference"], -3)
        self.assertEqual(differences["wind_bearing"]["difference"], 20)

    def test_precipitation_semantics(self):
        self.assertIsNone(normalize("precipitation", 1, "mm/h"))
        self.assertEqual(normalize("precipitation_rate", 1, "in/h"), 25.4)
        self.assertEqual(normalize("precipitation", 0, "mm"), 0)
