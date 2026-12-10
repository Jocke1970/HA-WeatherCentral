"""SMHI Local 1.6.9 enum and legacy compatibility."""
from datetime import datetime, timedelta, timezone
import unittest
from types import SimpleNamespace
from custom_components.weathercentral.provider_health import read_health, health_report
from custom_components.weathercentral.providers import discover, profile
from custom_components.weathercentral.core import snapshot
from custom_components.weathercentral.forecast import describe_series, select_series
from custom_components.weathercentral.frost import derive_frost

NOW = datetime(2026, 12, 10, 18, tzinfo=timezone.utc)

def source(state="current", age=10, ttl=90):
    health = read_health({"entity_id":"sensor.renamed_status", "state":state,
                         "attributes":{"last_success_at_iso":(NOW-timedelta(minutes=age)).isoformat(),
                                       "fetched_at":NOW.isoformat(), "ttl_minutes":ttl}})
    return {"entity_id":"weather.local", "profile":profile("smhi_local","local"),
            "state":"cloudy", "updated":NOW, "provider_health":health,
            "attributes":{"temperature":1, "temperature_unit":"°C"}}

def fallback():
    return {"entity_id":"weather.pirate", "profile":profile("pirateweather","pirate"),
            "state":"rainy","updated":NOW,"attributes":{"temperature":2,"temperature_unit":"°C"}}

class TestProviderHealth(unittest.TestCase):
    def test_native_registry(self):
        def ent(id, key, device="a"):
            return SimpleNamespace(entity_id=id, config_entry_id="x", platform="smhi_local",
                                   device_id=device, disabled_by=None, translation_key=None,
                                   unique_id="x_"+key)
        w=ent("weather.local","weather")
        self.assertEqual(discover(w,[w,ent("sensor.renamed","data_status"),ent("sensor.other","data_status","b")]),
                         {"provider_health":"sensor.renamed"})

    def test_enum_and_legacy(self):
        for state, expected in [("current","current"),("Aktuell","current"),("stale","stale"),
                                ("Gammal data","stale"),("Ingen data","no_data"),("no_data","no_data"),
                                ("unavailable","unknown")]:
            self.assertEqual(health_report(source(state)["provider_health"], NOW)["state"],expected)

    def test_success_clock_and_ttl(self):
        a=source(age=25)
        item=snapshot([a],NOW)["readings"]["temperature"]
        self.assertEqual(item["timestamp_basis"],"provider_last_success")
        self.assertEqual(item["age_minutes"],25)
        self.assertEqual(item["freshness"],"aging")
        self.assertEqual(snapshot([source(age=40,ttl=30),fallback()],NOW)["readings"]["temperature"]["value"],2)

    def test_stale_and_no_data(self):
        for state in ("stale","no_data"):
            out=snapshot([source(state),fallback()],NOW,consensus_enabled=True)
            self.assertEqual(out["readings"]["temperature"]["value"],2)
            self.assertEqual(out["condition"]["value"],"rainy")
            self.assertEqual(out["consensus"]["readings"],{})
        self.assertEqual(snapshot([source("stale")],NOW)["readings"]["temperature"]["freshness"],"stale")
        self.assertIsNone(snapshot([source("no_data")],NOW)["readings"]["temperature"])

    def test_unknown_status_preserves_legacy_clock(self):
        item=snapshot([source("unavailable")],NOW)["readings"]["temperature"]
        self.assertEqual(item["timestamp_basis"],"ha_state_update")

    def test_forecast_does_not_refresh_cached_age(self):
        stored={"forecast":[{"datetime":NOW.isoformat(),"temperature":-2}],
                "received":NOW,"provider_last_success":NOW-timedelta(minutes=30)}
        fresh=describe_series(stored,source(),"hourly",NOW)
        self.assertEqual(fresh["age_minutes"],30)
        stale=describe_series(stored,source("stale"),"hourly",NOW)
        self.assertEqual(stale["freshness"],"stale")
        self.assertIsNone(derive_frost([stale],NOW)["level"])
        missing=describe_series(stored,source("no_data"),"hourly",NOW)
        self.assertIsNone(select_series([missing]))

    def test_frost_rate_not_amount(self):
        series={"provider_id":"pirateweather","freshness":"fresh","forecast":[
            {"datetime":NOW.isoformat(),"temperature":0,"precipitation_rate":8}]}
        result=derive_frost([series],NOW)
        self.assertEqual(result["level"],3)
        self.assertIsNone(result["maxRain"])
        self.assertEqual(result["maxPrecipitationRate"],8)
