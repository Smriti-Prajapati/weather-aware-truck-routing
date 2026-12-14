import math
from datetime import timedelta

M_PER_MILE = 1609.344


def haversine_m(a, b):
    """a, b are (lat, lon)."""
    r = 6371000
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp = p2 - p1
    dl = math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def sample_route(coords, total_miles, step_miles):
    """Points every step_miles along a (lat, lon) polyline, plus the start and end.

    Returns a list of (mile_marker, lat, lon). The polyline length is rescaled to the
    routing API's reported distance so mile markers line up with the route summary.
    """
    cum = [0.0]
    for i in range(1, len(coords)):
        cum.append(cum[-1] + haversine_m(coords[i - 1], coords[i]))
    poly_len = cum[-1] or 1.0
    scale = total_miles * M_PER_MILE / poly_len

    targets = [0.0]
    m = step_miles
    while m < total_miles - 0.5:
        targets.append(m)
        m += step_miles
    targets.append(total_miles)

    out, j = [], 0
    for t in targets:
        d = t * M_PER_MILE / scale
        while j < len(cum) - 2 and cum[j + 1] < d:
            j += 1
        seg = cum[j + 1] - cum[j]
        f = 0 if seg == 0 else min(max((d - cum[j]) / seg, 0), 1)
        lat = coords[j][0] + (coords[j + 1][0] - coords[j][0]) * f
        lon = coords[j][1] + (coords[j + 1][1] - coords[j][1]) * f
        out.append((t, lat, lon))
    return out


def eta_at(depart, duration_s, mile, total_miles):
    frac = mile / total_miles if total_miles else 0
    return depart + timedelta(seconds=duration_s * frac)


def thin(coords, max_points):
    if len(coords) <= max_points:
        return coords
    stride = math.ceil(len(coords) / max_points)
    out = coords[::stride]
    if out[-1] != coords[-1]:
        out.append(coords[-1])
    return out
