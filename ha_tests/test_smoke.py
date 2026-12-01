"""Smoke tests with actual Home Assistant dependencies installed."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from homeassistant.components.sensor import SensorStateClass
from homeassistant.components.weather import WeatherEntityFeature

from custom_components.weathercentral.config_flow import schema, WeatherCentralConfigFlow
from custom_components.weathercentral.sensor import WeatherSnapshot
from custom_components.weathercentral.forecast_sensor import WeatherForecast, FEATURES
from custom_components.weathercentral.frost_sensor import FrostRisk
from custom_components.weathercentral.history_sensor import HistoryMetric


class HomeAssistantSmoke(unittest.TestCase):
    def test_config_schema(self):
        validated = schema({})({"primary_weather": "weather.example"})
        self.assertEqual(validated["primary_weather"], "weather.example")
        self.assertFalse(validated["enable_consensus"])
        self.assertEqual(validated["recovery_grace_seconds"], 120)
        self.assertIsNotNone(WeatherCentralConfigFlow)

    def test_entity_initialization(self):
        entry = SimpleNamespace(entry_id="test", data={"primary_weather": "weather.example"})
        snapshot = WeatherSnapshot(entry)
        forecast = WeatherForecast(entry, "hourly")
        frost = FrostRisk(entry, forecast)
        self.assertEqual(snapshot.unique_id, "test_snapshot")
        self.assertEqual(forecast.unique_id, "test_forecast_hourly")
        self.assertEqual(frost.unique_id, "test_frost_risk")
        self.assertEqual(FEATURES["hourly"], WeatherEntityFeature.FORECAST_HOURLY)
        history = HistoryMetric(Mock(), "test", "source", "weather.example", "example", "temperature")
        self.assertEqual(history.state_class, SensorStateClass.MEASUREMENT)
        self.assertEqual(history.native_unit_of_measurement, "°C")
