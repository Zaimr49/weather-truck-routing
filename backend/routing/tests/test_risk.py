from django.test import SimpleTestCase

from routing.services.risk import Level, Weather, assess, level_of, rain_score, snow_score, wind_score

L, M, H, S, N = Level


class ThresholdTests(SimpleTestCase):
    """Every boundary in the brief's table, just below and exactly on it."""

    def check(self, score, cases):
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(level_of(score(value)), expected)

    def test_wind(self):
        self.check(wind_score, [(0, L), (24.9, L), (25, M), (34.9, M), (35, H), (44.9, H), (45, S), (54.9, S), (55, N), (90, N)])

    def test_rain(self):
        self.check(rain_score, [(0, L), (0.09, L), (0.10, M), (0.24, M), (0.25, H), (0.49, H), (0.50, S), (1.00, S), (1.01, N)])

    def test_snow(self):
        self.check(snow_score, [(0, L), (0.4, L), (0.5, M), (0.9, M), (1.0, H), (1.9, H), (2.0, S), (3.0, S), (3.1, N)])


class LoadRuleTests(SimpleTestCase):
    def test_load_rules(self):
        cases = [
            (55, 0, N, False), (50, 30_000, S, False), (50, 30_001, N, True), (45, 45_000, N, True),
            (40, 40_000, H, False), (40, 40_001, S, True), (35, 45_000, S, True), (34.9, 45_000, M, False),
        ]
        for wind, load, level, raised in cases:
            with self.subTest(wind=wind, load=load):
                risk = assess(Weather(wind, 0, 0), load)
                self.assertEqual((risk.level, risk.load_rule), (level, raised))

    def test_score_never_falls_as_wind_rises(self):
        for load in (0, 35_000, 45_000):
            scores = [wind_score(w / 10, load) for w in range(0, 700)]
            self.assertEqual(scores, sorted(scores))


class AssessTests(SimpleTestCase):
    def test_worst_condition_wins(self):
        risk = assess(Weather(30, 0.6, 0), 10_000)
        self.assertEqual((risk.level, risk.cause), (S, "rain"))

    def test_calm_weather_has_no_cause(self):
        self.assertEqual(assess(Weather(5, 0, 0), 0).cause, "none")
