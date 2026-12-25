"""Turns a trip request into scored routes, a recommendation and a heatmap."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import cos, radians

from .geo import cell_of, haversine, simplify
from .risk import Level, assess
from .routes import ROUTE_COUNT, Route, find_routes
from .weather import choose_cell_size, load_forecasts

HEATMAP_HOURS = 48
# Forecasts per plan. Open-Meteo counts every place as one call and the free
# limit is 600 a minute and 10,000 a day, so the grids coarsen on long trips.
CHECKPOINT_BUDGET = 240
HEATMAP_BUDGET = 100
HEATMAP_SIZES = (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.75, 1.0, 1.5)


@dataclass(frozen=True)
class Trip:
    origin: tuple[float, float]
    destination: tuple[float, float]
    departure: datetime
    load_lb: float
    interval_mi: int


def checkpoint_miles(distance: float, interval: float) -> list[float]:
    """0, interval, 2 x interval ... and always the destination."""
    marks = [i * float(interval) for i in range(int(distance // interval) + 1)]
    if len(marks) > 1 and distance - marks[-1] < 1:
        marks.pop()  # avoid two checkpoints on top of each other at the end
    return marks + [distance]


def represented_miles(marks: list[float]) -> list[tuple[float, float]]:
    """The stretch each checkpoint speaks for: halfway to each neighbour."""
    edges = [marks[0], *((a + b) / 2 for a, b in zip(marks, marks[1:])), marks[-1]]
    return list(zip(edges, edges[1:]))


def ranking_key(summary: dict) -> tuple:
    """The brief's order, after one safety rule: avoid No Travel miles first.

    Average risk is rounded to 0.1 so that a difference nobody would notice on
    the road cannot outweigh hours of extra driving.
    """
    miles = summary["milesByLevel"]
    return (
        round(miles["NO_TRAVEL"], 1),
        round(miles["SEVERE"], 1),
        round(miles["HIGH"], 1),
        round(summary["averageRisk"], 1),
        summary["durationSeconds"],
    )


def _slice(route: Route, start: float, end: float, tolerance: float):
    inside = [p for p, m in zip(route.points, route.miles) if start < m < end]
    return simplify([route.at_mile(start)[0], *inside, route.at_mile(end)[0]], tolerance)


def score_route(route: Route, trip: Trip, forecast_at) -> dict:
    marks = checkpoint_miles(route.distance_mi, trip.interval_mi)
    tolerance = min(max(route.distance_mi / 1500, 0.02), 1.0)
    miles = {level.name: 0.0 for level in Level}
    checkpoints, segments, weighted = [], [], 0.0
    for mark, (start, end) in zip(marks, represented_miles(marks)):
        point, seconds = route.at_mile(mark)
        eta = trip.departure + timedelta(seconds=seconds)
        weather = forecast_at(point, eta)
        risk = assess(weather, trip.load_lb)
        miles[risk.level.name] += end - start
        weighted += risk.score * (end - start)
        checkpoints.append({
            "mile": round(mark, 1),
            "lat": round(point[0], 5),
            "lon": round(point[1], 5),
            "eta": eta.isoformat(),
            "windMph": weather.wind_mph,
            "rainInHr": weather.rain_in_hr,
            "snowInHr": weather.snow_in_hr,
            "level": risk.level.name,
            "score": risk.score,
            "cause": risk.cause,
            "loadRule": risk.load_rule,
        })
        line = [[round(lon, 5), round(lat, 5)] for lat, lon in _slice(route, start, end, tolerance)]
        if segments and segments[-1]["level"] == risk.level.name:
            segments[-1]["line"] += line[1:]
        else:
            segments.append({"level": risk.level.name, "line": line})
    return {
        "distanceMiles": round(route.distance_mi, 1),
        "durationSeconds": round(route.duration_s),
        "arrival": checkpoints[-1]["eta"],
        "milesByLevel": {k: round(v, 1) for k, v in miles.items()},
        "averageRisk": round(weighted / route.distance_mi, 2),
        "worstLevel": max(Level[c["level"]] for c in checkpoints).name,
        "checkpoints": checkpoints,
        "segments": segments,
    }


def explain(ranked: list[dict]) -> str:
    """One sentence on why the first route won, naming the deciding factor."""
    best = ranked[0]
    if best["milesByLevel"]["NO_TRAVEL"] > 0:
        return "Every route has No Travel conditions. Do not depart at this time; try a later departure."
    if len(ranked) == 1:
        return "This is the only route found."
    a, b = ranking_key(best), ranking_key(ranked[1])
    if a[0] != b[0]:
        return f"It avoids No Travel conditions. The next best route has {b[0]:.0f} No Travel miles."
    if a[1] != b[1]:
        return f"It has the fewest Severe miles: {a[1]:.0f}, against {b[1]:.0f} on the next best route."
    if a[2] != b[2]:
        return f"Severe miles are equal, and it has the fewest High miles: {a[2]:.0f}, against {b[2]:.0f}."
    if a[3] != b[3]:
        return f"Severe and High miles are equal, and it has the lowest average risk: {a[3]:.1f}, against {b[3]:.1f}."
    minutes = round((b[4] - a[4]) / 60)
    return f"Weather risk is equal, and it is the fastest, by {minutes} min."


def corridor_points(routes: list[Route], direct_mi: float) -> list[tuple[float, float]]:
    """Points along every route, plus points to each side, for the heatmap."""
    half_width = min(max(direct_mi * 0.07, 12), 60)
    step = half_width / 2
    points = []
    for route in routes:
        mile = 0.0
        while mile <= route.distance_mi:
            (lat, lon), _ = route.at_mile(mile)
            for dy in (-1, -0.5, 0, 0.5, 1):
                for dx in (-1, -0.5, 0, 0.5, 1):
                    if dx * dx + dy * dy <= 1.01:
                        points.append((
                            lat + dy * half_width / 69,
                            lon + dx * half_width / (69 * cos(radians(lat))),
                        ))
            mile += step
    return points


def build_heatmap(routes, trip: Trip, size, cells, forecasts) -> dict:
    ordered = sorted(cells)
    hours = [trip.departure + timedelta(hours=h) for h in range(HEATMAP_HOURS + 1)]
    return {
        "cellDegrees": size,
        "points": [[round(col * size, 3), round(row * size, 3)] for row, col in ordered],
        "hours": [h.isoformat() for h in hours],
        "scores": [
            [round(assess(forecasts[c].at(h.timestamp()), trip.load_lb).score, 2) for c in ordered]
            for h in hours
        ],
    }


def plan_trip(trip: Trip) -> dict:
    routes = find_routes(trip.origin, trip.destination, trip.load_lb)
    longest = max(r.duration_s for r in routes)
    end = trip.departure + timedelta(seconds=max(longest, HEATMAP_HOURS * 3600), hours=1)

    marks = [
        route.at_mile(m)[0]
        for route in routes
        for m in checkpoint_miles(route.distance_mi, trip.interval_mi)
    ]
    size, cells = choose_cell_size(marks, CHECKPOINT_BUDGET)
    forecasts = load_forecasts(cells, size, trip.departure, end)
    direct = haversine(trip.origin, trip.destination)
    heat_size, heat_cells = choose_cell_size(corridor_points(routes, direct), HEATMAP_BUDGET, HEATMAP_SIZES)
    heat_forecasts = load_forecasts(heat_cells, heat_size, trip.departure, end)

    def forecast_at(point, when):
        return forecasts[cell_of(point, size)].at(when.timestamp())

    ranked = sorted((score_route(r, trip, forecast_at) for r in routes), key=ranking_key)
    for i, route in enumerate(ranked):
        route["id"] = "ABC"[i]
        route["recommended"] = i == 0 and route["milesByLevel"]["NO_TRAVEL"] == 0
    return {
        "routes": ranked,
        "safeToTravel": ranked[0]["recommended"],
        "reason": explain(ranked),
        "notice": None if len(ranked) == ROUTE_COUNT else (
            f"Only {len(ranked)} clearly different route{'s' if len(ranked) > 1 else ''} found for this trip."
        ),
        "weatherGridMiles": round(size * 69),
        "heatmap": build_heatmap(routes, trip, heat_size, heat_cells, heat_forecasts),
    }
