from datetime import datetime, timezone
import unittest

from custom_components.weathercentral.core import snapshot
from custom_components.weathercentral.forecast import summary_facts

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


class CardContractTest(unittest.TestCase):
    def test_condition_and_dew(self):
        source = {"entity_id": "weather.example", "state": "cloudy", "updated": NOW,
                  "attributes": {"temperature": 10, "temperature_unit": "°C", "humidity": 100}}
        data = snapshot([source], NOW)
        self.assertEqual(data["condition"]["value"], "cloudy")
        self.assertAlmostEqual(data["readings"]["dew_point"]["value"], 10)
        self.assertTrue(data["readings"]["dew_point"]["derived"])
        source["state"] = "unavailable"
        self.assertIsNone(snapshot([source], NOW)["condition"])

    def test_summary(self):
        facts = summary_facts({"forecast": [{"datetime": NOW.isoformat(), "condition": "snowy", "temperature": 0}]})
        self.assertEqual(facts["wet_days"], [NOW.isoformat()])
        self.assertEqual(facts["highest"]["value"], 0)
        self.assertIsNone(summary_facts(None))
