"""The brief's risk and load rules. Pure functions, no I/O.

Each condition is turned into a continuous score in which every whole number is
a threshold from the brief:

    0-1 Low   1-2 Moderate   2-3 High   3-4 Severe   4 No Travel

The map colours use the score and checkpoints use its level, so the two can
never disagree.
"""
from dataclasses import dataclass
from enum import IntEnum


class Level(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


# Lower bound of Moderate, High, Severe and No Travel.
WIND_MPH = (25, 35, 45, 55)
RAIN_IN_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_IN_HR = (0.5, 1.0, 2.0, 3.0)

HEAVY_LOAD_LB = 30_000  # over this, 45-54 mph wind becomes No Travel
VERY_HEAVY_LOAD_LB = 40_000  # over this, 35-44 mph wind becomes Severe


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class Risk:
    level: Level
    score: float
    cause: str  # "wind", "rain", "snow", or "none" when everything is Low
    load_rule: bool  # True when the load weight raised the level


def _interpolate(value: float, anchors: list[tuple[float, float]]) -> float:
    if value <= 0:
        return 0.0
    for (x0, y0), (x1, y1) in zip(anchors, anchors[1:]):
        if value < x1:
            return y0 + (y1 - y0) * (value - x0) / (x1 - x0)
    return anchors[-1][1]


def _anchors(thresholds) -> list[tuple[float, float]]:
    return [(0.0, 0.0)] + [(float(t), float(i)) for i, t in enumerate(thresholds, start=1)]


def wind_score(mph: float, load_lb: float = 0) -> float:
    score = _interpolate(mph, _anchors(WIND_MPH))
    level = level_of(score)
    if level == Level.SEVERE and load_lb > HEAVY_LOAD_LB:
        return 4.0
    if level == Level.HIGH and load_lb > VERY_HEAVY_LOAD_LB:
        return score + 1  # High becomes Severe, keeping its position in the band
    return score


def _precipitation_score(rate: float, thresholds) -> float:
    # The brief makes wind No Travel at ">= 55" but rain and snow only at "> max",
    # so a rate of exactly the maximum is still Severe.
    if rate == thresholds[-1]:
        return 3.999
    return _interpolate(rate, _anchors(thresholds))


def rain_score(rate: float) -> float:
    return _precipitation_score(rate, RAIN_IN_HR)


def snow_score(rate: float) -> float:
    return _precipitation_score(rate, SNOW_IN_HR)


def level_of(score: float) -> Level:
    return Level(min(int(score + 1e-9), 4))


def assess(weather: Weather, load_lb: float) -> Risk:
    """Overall risk is the worst single condition after the load rules."""
    scores = {
        "wind": wind_score(weather.wind_mph, load_lb),
        "rain": rain_score(weather.rain_in_hr),
        "snow": snow_score(weather.snow_in_hr),
    }
    cause = max(scores, key=scores.get)
    level = level_of(scores[cause])
    raised = cause == "wind" and level > level_of(wind_score(weather.wind_mph))
    return Risk(level, round(scores[cause], 3), cause if level else "none", raised)
