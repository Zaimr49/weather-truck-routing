"""Finds three distinct routes.

Valhalla's truck profile is the main engine. Its public server stops at about
930 miles, so longer trips use OSRM. Routing engines often return only one or
two alternatives, so missing options are built by routing through a point to
one side of the direct line and keeping only results that really differ.
"""
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from math import cos, radians

from django.conf import settings
from django.core.cache import cache

from .geo import decode_polyline, haversine, shared_fraction
from .http import UpstreamError, request_json

ROUTE_COUNT = 3
VALHALLA_MAX_LINE_MI = 750  # straight-line; the road distance is roughly 20% longer
METRES_PER_MILE = 1609.344
LB_PER_TONNE = 2204.62
EMPTY_TRUCK_LB = 33_000
MAX_SHARED = 0.80  # a route sharing more road than this is not a clear alternative
MAX_SHARED_FALLBACK = 0.93  # accepted only when three clear alternatives do not exist
MAX_SLOWDOWN = 1.6
MAX_SNAP_MI = 15  # engines move a point to the nearest road, even across an ocean

# Interstate hubs, used to build alternatives for trips too long for Valhalla.
HUBS = [
    (47.61, -122.33), (45.52, -122.68), (43.62, -116.20), (46.87, -113.99), (45.78, -108.50),
    (40.76, -111.89), (39.53, -119.81), (38.58, -121.49), (35.37, -119.02), (36.17, -115.14),
    (33.45, -112.07), (35.20, -111.65), (35.08, -106.65), (31.76, -106.49), (39.74, -104.99),
    (41.14, -104.82), (46.88, -96.79), (44.08, -103.23), (43.55, -96.73), (41.26, -95.93),
    (39.10, -94.58), (37.69, -97.34), (35.47, -97.52), (35.22, -101.83), (32.78, -96.80),
    (29.42, -98.49), (29.76, -95.37), (44.98, -93.27), (41.59, -93.62), (38.63, -90.20),
    (34.75, -92.29), (35.15, -90.05), (32.30, -90.18), (30.45, -91.15), (43.04, -87.91),
    (41.60, -87.34), (39.77, -86.16), (38.25, -85.76), (36.16, -86.78), (33.52, -86.80),
    (33.75, -84.39), (30.33, -81.66), (41.65, -83.54), (39.96, -83.00), (39.10, -84.51),
    (35.96, -83.92), (35.23, -80.84), (41.50, -81.69), (40.44, -79.99), (38.35, -81.63),
    (37.27, -79.94), (37.54, -77.44), (42.89, -78.88), (40.27, -76.88), (39.29, -76.61),
    (42.65, -73.75), (42.36, -71.06),
]


@dataclass
class Route:
    """A drivable line with cumulative miles and seconds at every vertex."""

    points: list[tuple[float, float]]
    miles: list[float]
    seconds: list[float]

    @property
    def distance_mi(self) -> float:
        return self.miles[-1]

    @property
    def duration_s(self) -> float:
        return self.seconds[-1]

    def at_mile(self, mile: float) -> tuple[tuple[float, float], float]:
        """Position and seconds since departure at a distance along the route."""
        if mile >= self.miles[-1]:
            return self.points[-1], self.seconds[-1]
        i = max(bisect_right(self.miles, mile) - 1, 0)
        span = self.miles[i + 1] - self.miles[i]
        f = (mile - self.miles[i]) / span if span else 0.0
        (lat0, lon0), (lat1, lon1) = self.points[i], self.points[i + 1]
        seconds = self.seconds[i] + f * (self.seconds[i + 1] - self.seconds[i])
        return (lat0 + f * (lat1 - lat0), lon0 + f * (lon1 - lon0)), seconds


def build_route(pieces) -> Route:
    """Join (points, miles, seconds) pieces, one per manoeuvre.

    Keeping each manoeuvre's own speed matters: an ETA from the trip average
    would be wrong wherever the truck leaves the motorway.
    """
    points, miles, seconds = [], [0.0], [0.0]
    for piece, piece_miles, piece_seconds in pieces:
        if not points:
            points.append(piece[0])
        steps = [haversine(a, b) for a, b in zip(piece, piece[1:])]
        total = sum(steps)
        if not total:
            continue
        for point, step in zip(piece[1:], steps):
            points.append(point)
            miles.append(miles[-1] + piece_miles * step / total)
            seconds.append(seconds[-1] + piece_seconds * step / total)
    return Route(points, miles, seconds)


def _parse_valhalla(trip) -> Route:
    pieces = []
    for leg in trip["legs"]:
        shape = decode_polyline(leg["shape"])
        for m in leg["maneuvers"]:
            piece = shape[m["begin_shape_index"] : m["end_shape_index"] + 1]
            if len(piece) > 1:
                pieces.append((piece, m["length"], m["time"]))
    return build_route(pieces)


def _valhalla(origin, destination, load_lb, via=None) -> list[Route]:
    locations = [{"lat": origin[0], "lon": origin[1]}, {"lat": destination[0], "lon": destination[1]}]
    if via:
        locations.insert(1, {
            "lat": via[0], "lon": via[1], "type": "through",
            "search_filter": {"min_road_class": "trunk"},
        })
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {"truck": {"weight": round((EMPTY_TRUCK_LB + load_lb) / LB_PER_TONNE, 1)}},
        "units": "miles",
    }
    if not via:
        body["alternates"] = ROUTE_COUNT - 1
    data = request_json("routing", "POST", f"{settings.VALHALLA_URL}/route", json=body)
    return [_parse_valhalla(t) for t in [data["trip"], *(a["trip"] for a in data.get("alternates", []))]]


def _osrm(origin, destination, via=None) -> list[Route]:
    stops = [origin, via, destination] if via else [origin, destination]
    path = ";".join(f"{lon},{lat}" for lat, lon in stops)
    params = {"overview": "false", "steps": "true", "geometries": "polyline6"}
    if not via:
        params["alternatives"] = ROUTE_COUNT
    data = request_json("routing", "GET", f"{settings.OSRM_URL}/route/v1/driving/{path}", params=params)
    routes = []
    for route in data.get("routes", []):
        pieces = [
            (decode_polyline(s["geometry"]), s["distance"] / METRES_PER_MILE, s["duration"])
            for leg in route["legs"]
            for s in leg["steps"]
        ]
        routes.append(build_route([p for p in pieces if len(p[0]) > 1]))
    return routes


def side_points(origin, destination) -> list[tuple[float, float]]:
    """Points beside the middle of the trip, alternating sides, nearest first."""
    lat, lon = (origin[0] + destination[0]) / 2, (origin[1] + destination[1]) / 2
    scale = cos(radians(lat))
    north, east = destination[0] - origin[0], (destination[1] - origin[1]) * scale
    return [
        (lat + east * f, lon - north * f / scale)
        for f in (0.14, -0.14, 0.24, -0.24)
    ]


def side_hubs(origin, destination) -> list[tuple[float, float]]:
    """Hub cities that add a sensible detour, alternating sides of the line."""
    direct = haversine(origin, destination)
    left, right = [], []
    for hub in HUBS:
        to_hub, from_hub = haversine(origin, hub), haversine(hub, destination)
        extra = (to_hub + from_hub) / direct
        if 1.02 < extra < 1.25 and min(to_hub, from_hub) > 0.25 * direct:
            cross = (destination[1] - origin[1]) * (hub[0] - origin[0]) - (
                destination[0] - origin[0]
            ) * (hub[1] - origin[1])
            (left if cross > 0 else right).append((extra, hub))
    left.sort()
    right.sort()
    # The shortest, a middling and the longest detour on each side, for variety.
    ordered = []
    for pick in (lambda n: 0, lambda n: n // 2, lambda n: n - 1):
        ordered += [side[pick(len(side))][1] for side in (left, right) if side]
    return list(dict.fromkeys(ordered))


def pick_distinct(candidates: list[Route], max_shared=MAX_SHARED, chosen=(), limit=ROUTE_COUNT) -> list[Route]:
    """Fastest first, skipping near-copies and routes that are far too slow."""
    chosen = list(chosen)
    for route in sorted(candidates, key=lambda r: r.duration_s):
        if len(chosen) == limit:
            break
        if chosen and route.duration_s > MAX_SLOWDOWN * chosen[0].duration_s:
            break
        if all(shared_fraction(route.points, other.points) <= max_shared for other in chosen):
            chosen.append(route)
    return chosen


def reaches(route: Route, origin, destination) -> bool:
    """False when the engine silently started or ended the route somewhere else."""
    return (
        haversine(route.points[0], origin) <= MAX_SNAP_MI
        and haversine(route.points[-1], destination) <= MAX_SNAP_MI
    )


def find_routes(origin, destination, load_lb: float) -> list[Route]:
    key = f"routes:{origin}:{destination}:{round(load_lb, -3)}".replace(" ", "")
    if (cached := cache.get(key)) is not None:
        return cached

    use_valhalla = haversine(origin, destination) <= VALHALLA_MAX_LINE_MI
    if use_valhalla:
        try:
            candidates = _valhalla(origin, destination, load_lb)
        except UpstreamError as error:
            if error.status == 400:
                raise UpstreamError("No truck route was found between these places.", 400) from error
            use_valhalla = False
    if not use_valhalla:
        try:
            candidates = _osrm(origin, destination)
        except UpstreamError as error:
            if error.status == 400:
                raise UpstreamError("No truck route was found between these places.", 400) from error
            raise

    if len(pick_distinct(candidates)) < ROUTE_COUNT:
        def detour(via):
            try:
                return _valhalla(origin, destination, load_lb, via) if use_valhalla else _osrm(origin, destination, via)
            except UpstreamError:
                return []  # one failed detour should not fail the whole plan

        vias = side_points(origin, destination) if use_valhalla else side_hubs(origin, destination)
        with ThreadPoolExecutor(2) as pool:
            for found in pool.map(detour, vias):
                candidates += found

    candidates = [r for r in candidates if reaches(r, origin, destination)]
    routes = pick_distinct(candidates)
    if len(routes) < ROUTE_COUNT:
        routes = pick_distinct(candidates, MAX_SHARED_FALLBACK, chosen=routes)
    if not routes:
        raise UpstreamError("No truck route was found between these places.", 400)
    cache.set(key, routes, 3600)
    return routes
