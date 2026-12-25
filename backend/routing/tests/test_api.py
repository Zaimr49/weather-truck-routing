from datetime import timedelta
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import SimpleTestCase
from django.utils import timezone

from routing.services.http import UpstreamError, request_json
from routing.services.routes import build_route
from routing.services.weather import Forecast

CHICAGO, DENVER = {"lat": 41.88, "lon": -87.63}, {"lat": 39.74, "lon": -104.99}


def fake_routes(*_):
    ends = (41.88, -87.63), (39.74, -104.99)
    return [build_route([([ends[0], (mid, -96), ends[1]], 1000, 57600)]) for mid in (41, 38, 44)]


def fake_forecasts(cells, size, start, end):
    first = int(start.timestamp()) // 3600 * 3600
    # Severe wind everywhere north of 42.5 degrees.
    return {c: Forecast(first, [50 if c[0] * size > 42.5 else 10] * 80, [0] * 80, [0] * 80) for c in cells}


class PlanApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def body(self, **changes):
        departure = (timezone.now() + timedelta(hours=1)).isoformat()
        return {"origin": CHICAGO, "destination": DENVER, "departure": departure, "loadLb": 20000, "intervalMiles": 50} | changes

    def post(self, **changes):
        return self.client.post("/api/plan", self.body(**changes), content_type="application/json")

    @patch("routing.services.planner.load_forecasts", fake_forecasts)
    @patch("routing.services.planner.find_routes", fake_routes)
    def test_plan(self):
        data = self.post().json()
        self.assertEqual(len(data["routes"]), 3)
        self.assertEqual([r["recommended"] for r in data["routes"]], [True, False, False])
        self.assertEqual(data["routes"][-1]["worstLevel"], "SEVERE")
        self.assertEqual(len(data["heatmap"]["hours"]), 49)
        self.assertEqual(len(data["heatmap"]["scores"][0]), len(data["heatmap"]["points"]))

    def test_bad_input(self):
        past = (timezone.now() - timedelta(days=1)).isoformat()
        far = (timezone.now() + timedelta(days=40)).isoformat()
        for change in ({"intervalMiles": 30}, {"loadLb": -5}, {"loadLb": "NaN"}, {"departure": past}, {"departure": far}, {"destination": CHICAGO}):
            with self.subTest(change=change):
                response = self.post(**change)
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json()["error"])

    @patch("routing.services.planner.find_routes", side_effect=UpstreamError("The routing service could not be reached."))
    def test_outside_service_failure_is_reported(self, _):
        response = self.post()
        self.assertEqual(response.status_code, 503)
        self.assertIn("routing service", response.json()["error"])


class RetryTests(SimpleTestCase):
    @staticmethod
    def answer(status):
        return Mock(status_code=status, ok=status < 400, json=lambda: {"status": status})

    @patch("routing.services.http.time.sleep")
    def test_a_brief_failure_is_retried_once(self, _):
        with patch("routing.services.http.requests.request", side_effect=[self.answer(503), self.answer(200)]):
            self.assertEqual(request_json("weather", "GET", "x"), {"status": 200})
        with patch("routing.services.http.requests.request", side_effect=[self.answer(503)] * 2):
            with self.assertRaises(UpstreamError):
                request_json("weather", "GET", "x")

    @patch("routing.services.http.requests.request")
    def test_a_usage_limit_is_not_retried(self, request):
        request.return_value = self.answer(429)
        with self.assertRaisesMessage(UpstreamError, "limit"):
            request_json("weather", "GET", "x")
        self.assertEqual(request.call_count, 1)
