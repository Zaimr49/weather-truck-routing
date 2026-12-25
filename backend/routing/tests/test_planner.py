from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from routing.services.planner import Trip, checkpoint_miles, explain, ranking_key, represented_miles, score_route
from routing.services.risk import Level, Weather
from routing.services.routes import Route, build_route, pick_distinct, reaches
from routing.services.weather import Forecast

START = datetime(2027, 1, 5, 12, tzinfo=timezone.utc)


def summary(no_travel=0, severe=0, high=0, average=0.5, hours=10):
    return {
        "milesByLevel": {"NO_TRAVEL": no_travel, "SEVERE": severe, "HIGH": high},
        "averageRisk": average,
        "durationSeconds": hours * 3600,
    }


class CheckpointTests(SimpleTestCase):
    def test_every_interval_plus_destination(self):
        self.assertEqual(checkpoint_miles(60, 25), [0, 25, 50, 60])
        self.assertEqual(checkpoint_miles(50, 25), [0, 25, 50])
        self.assertEqual(checkpoint_miles(8, 25), [0, 8])

    def test_represented_miles_cover_the_route_once(self):
        spans = represented_miles([0, 25, 50, 60])
        self.assertEqual(spans, [(0, 12.5), (12.5, 37.5), (37.5, 55), (55, 60)])


class RouteTests(SimpleTestCase):
    def test_eta_uses_each_stretch_speed_not_the_trip_average(self):
        # 60 miles in one hour, then 30 miles in one hour.
        route = build_route([([(40, -100), (40, -99)], 60, 3600), ([(40, -99), (40, -98.5)], 30, 3600)])
        self.assertAlmostEqual(route.at_mile(60)[1], 3600)
        self.assertAlmostEqual(route.at_mile(75)[1], 5400)

    def test_near_copies_are_not_alternatives(self):
        def line(lat, seconds):
            points = [(lat, -100 + i / 20) for i in range(40)]
            return Route(points, list(range(40)), [seconds * i / 39 for i in range(40)])

        fast, copy, other, slow = line(40, 100), line(40.01, 101), line(41, 120), line(43, 300)
        self.assertEqual(pick_distinct([slow, other, copy, fast]), [fast, other])

    def test_route_that_starts_somewhere_else_is_rejected(self):
        route = build_route([([(38.8, -9.5), (51.5, -0.1)], 1300, 90000)])
        self.assertFalse(reaches(route, (41.88, -87.63), (51.5, -0.1)))
        self.assertTrue(reaches(route, (38.8, -9.4), (51.5, -0.1)))


class ForecastTests(SimpleTestCase):
    forecast = Forecast(0, wind=[10, 20, 30], rain=[0, 0.3, 0], snow=[0, 0, 0])

    def test_wind_is_interpolated(self):
        self.assertAlmostEqual(self.forecast.at(1800).wind_mph, 15)

    def test_rain_belongs_to_the_hour_that_contains_the_time(self):
        self.assertEqual(self.forecast.at(1200).rain_in_hr, 0.3)
        self.assertEqual(self.forecast.at(4000).rain_in_hr, 0)

    def test_level_is_judged_on_the_number_shown(self):
        weather = Forecast(0, wind=[24.96, 24.96], rain=[0, 0.004], snow=[0, 0.496]).at(1800)
        self.assertEqual((weather.wind_mph, weather.rain_in_hr, weather.snow_in_hr), (25.0, 0.0, 0.5))

    def test_time_outside_the_forecast_is_an_error(self):
        with self.assertRaises(ValueError):
            self.forecast.at(9999)


class RankingTests(SimpleTestCase):
    def best(self, *routes):
        return min(range(len(routes)), key=lambda i: ranking_key(routes[i]))

    def test_order_of_preference(self):
        self.assertEqual(self.best(summary(no_travel=5), summary(severe=90)), 1)
        self.assertEqual(self.best(summary(severe=10, hours=5), summary(severe=5, high=80, hours=9)), 1)
        self.assertEqual(self.best(summary(high=20, average=0.1), summary(high=10, average=0.9)), 1)
        self.assertEqual(self.best(summary(average=0.9, hours=5), summary(average=0.4, hours=9)), 1)
        self.assertEqual(self.best(summary(hours=11), summary(hours=10)), 1)

    def test_reason_names_the_deciding_factor(self):
        self.assertIn("fewest Severe miles: 5, against 10", explain([summary(severe=5), summary(severe=10)]))
        self.assertIn("fastest, by 60 min", explain([summary(hours=10), summary(hours=11)]))
        self.assertIn("Do not depart", explain([summary(no_travel=5), summary(no_travel=9)]))


class ScoreRouteTests(SimpleTestCase):
    def test_weather_is_read_at_each_arrival_time(self):
        route = build_route([([(40, -100), (40, -99), (40, -98)], 100, 7200)])
        trip = Trip((40, -100), (40, -98), START, 45_000, 50)

        # A wind front that arrives one hour after departure.
        def forecast_at(point, when):
            return Weather(40 if when >= START + timedelta(hours=1) else 5, 0, 0)

        result = score_route(route, trip, forecast_at)
        self.assertEqual([c["level"] for c in result["checkpoints"]], ["LOW", "SEVERE", "SEVERE"])
        self.assertEqual(result["milesByLevel"]["SEVERE"], 75.0)
        self.assertEqual(result["milesByLevel"]["LOW"], 25.0)
        self.assertEqual(result["worstLevel"], Level.SEVERE.name)
