"""Hourly forecasts from Open-Meteo for many places at once."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from math import ceil

from django.conf import settings
from django.core.cache import cache

from .geo import cell_of
from .http import UpstreamError, request_json
from .risk import Weather

HOUR = 3600
BATCH = 100
CACHE_SECONDS = 1800
FORECAST_DAYS = 15
EXACT = 0.01  # degrees, under a mile: in effect the place itself
VARIABLES = "wind_speed_10m,rain,showers,snowfall"


class Forecast:
    """Hourly weather for one place, starting at `start` (epoch seconds)."""

    __slots__ = ("start", "wind", "rain", "snow")

    def __init__(self, start, wind, rain, snow):
        self.start, self.wind, self.rain, self.snow = start, wind, rain, snow

    def at(self, epoch: float) -> Weather:
        x = (epoch - self.start) / HOUR
        last = len(self.wind) - 1
        if not 0 <= x <= last:
            raise ValueError("Time is outside the forecast")
        i = min(int(x), last - 1)
        wind = self.wind[i] + (x - i) * (self.wind[i + 1] - self.wind[i])
        # Wind is an instant value, so it is interpolated. Rain and snow are totals
        # for the hour *ending* at each timestamp, so 14:20 belongs to 15:00.
        j = ceil(x)
        # Rounded here, so the level is judged on exactly the numbers the driver sees.
        return Weather(round(wind, 1), round(self.rain[j], 2), round(self.snow[j], 2))


def _parse(place) -> Forecast:
    hourly = place["hourly"]

    def series(name):
        return [v or 0.0 for v in hourly[name]]

    if any(v is None for v in hourly["wind_speed_10m"]):
        raise UpstreamError("The forecast does not reach far enough for this trip. Choose an earlier departure.", 400)
    rain = [a + b for a, b in zip(series("rain"), series("showers"))]
    return Forecast(hourly["time"][0], series("wind_speed_10m"), rain, series("snowfall"))


def _fetch(cells, size, start_date, end_date) -> list[Forecast]:
    data = request_json("weather", "GET", f"{settings.OPEN_METEO_URL}/v1/forecast", params={
        "latitude": ",".join(f"{row * size:.4f}" for row, _ in cells),
        "longitude": ",".join(f"{col * size:.4f}" for _, col in cells),
        "hourly": VARIABLES,
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "GMT",
        "start_date": start_date,
        "end_date": end_date,
    })
    return [_parse(place) for place in (data if isinstance(data, list) else [data])]


def load_forecasts(cells, size: float, start: datetime, end: datetime) -> dict[tuple[int, int], Forecast]:
    """Forecasts for grid cells, covering start to end. Cached per cell."""
    start_date = start.astimezone(timezone.utc).date().isoformat()
    end_date = (end.astimezone(timezone.utc) + timedelta(hours=1)).date().isoformat()
    keys = {f"wx:{size}:{r}:{c}:{start_date}:{end_date}": (r, c) for r, c in cells}
    found = {keys[k]: v for k, v in cache.get_many(keys).items()}
    missing = [cell for cell in keys.values() if cell not in found]
    batches = [missing[i : i + BATCH] for i in range(0, len(missing), BATCH)]
    with ThreadPoolExecutor(4) as pool:
        results = pool.map(lambda b: _fetch(b, size, start_date, end_date), batches)
        for batch, forecasts in zip(batches, results):
            fresh = dict(zip(batch, forecasts))
            found.update(fresh)
            cache.set_many(
                {f"wx:{size}:{r}:{c}:{start_date}:{end_date}": f for (r, c), f in fresh.items()}, CACHE_SECONDS
            )
    return found


def choose_cell_size(points, budget: int, sizes=(EXACT, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.75, 1.0, 1.5)):
    """Finest grid within the budget. Mountains need it: weather differs a lot over a few miles."""
    for size in sizes:
        cells = {cell_of(p, size) for p in points}
        if len(cells) <= budget:
            break
    return size, cells
