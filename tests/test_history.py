from datetime import datetime, timedelta, timezone
import unittest

from custom_components.weathercentral.core import snapshot
from custom_components.weathercentral.history import sample_history, HISTORY_FIELDS

NOW = datetime(2026, 12, 1, 12, 15, tzinfo=timezone.utc)


def source(name, temp, age=0, **attrs):
    return {"entity_id": "weather." + name, "state": "cloudy", "updated": NOW - timedelta(minutes=age),
            "attributes": {"temperature": temp, "temperature_unit": "°C", **attrs}}


class HistoryTest(unittest.TestCase):
    def test_synchronized_without_fallback(self):
        data = snapshot([source("a", None), source("b", 0, wind_speed=36, wind_speed_unit="km/h")], NOW)
        samples = sample_history(data, NOW)
        self.assertEqual(len(samples), 2 * len(HISTORY_FIELDS))
        self.assertIsNone(samples[("weather.a", "temperature")]["value"])
        self.assertEqual(samples[("weather.b", "temperature")]["value"], 0)
        self.assertEqual(samples[("weather.b", "wind_speed")]["value"], 10)
        self.assertEqual({item["sampled_at"] for item in samples.values()}, {NOW.isoformat()})

    def test_stale_not_recorded_as_value(self):
        samples = sample_history(snapshot([source("a", 9, age=500)], NOW), NOW)
        sample = samples[("weather.a", "temperature")]
        self.assertIsNone(sample["value"])
        self.assertEqual(sample["freshness"], "stale")
        self.assertEqual(sample["source_updated"], (NOW - timedelta(minutes=500)).isoformat())

    def test_selected_count(self):
        for count in (1, 2, 3):
            data = snapshot([source(str(index), index) for index in range(count)], NOW)
            self.assertEqual(len(sample_history(data, NOW)), count * len(HISTORY_FIELDS))
