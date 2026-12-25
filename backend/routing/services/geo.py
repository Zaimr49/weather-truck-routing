"""Small geometry helpers. Points are (lat, lon); distances are miles."""
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MI = 3958.8


def haversine(a, b) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * asin(min(1, sqrt(h)))


def decode_polyline(encoded: str, precision: int = 6) -> list[tuple[float, float]]:
    factor = 10**precision
    points, index, lat, lon = [], 0, 0, 0
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append((lat / factor, lon / factor))
    return points


def simplify(points, tolerance_mi: float):
    """Drop points closer together than the tolerance. Always keeps both ends."""
    if len(points) < 3:
        return list(points)
    kept = [points[0]]
    for point in points[1:-1]:
        if haversine(kept[-1], point) >= tolerance_mi:
            kept.append(point)
    return kept + [points[-1]]


def cell_of(point, size: float) -> tuple[int, int]:
    return round(point[0] / size), round(point[1] / size)


def shared_fraction(a, b, size: float = 0.06) -> float:
    """Share of line a that runs within about one cell (4 miles) of line b."""
    near = {
        (row + dr, col + dc)
        for row, col in (cell_of(p, size) for p in b)
        for dr in (-1, 0, 1)
        for dc in (-1, 0, 1)
    }
    return sum(cell_of(p, size) in near for p in a) / len(a)
