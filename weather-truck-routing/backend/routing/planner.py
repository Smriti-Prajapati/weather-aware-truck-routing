from datetime import timedelta

from . import geo, providers, risk

VALID_INTERVALS = (10, 25, 50)
CORRIDOR_STEP = 25
MAX_CORRIDOR_POINTS = 60


def auto_interval(miles):
    if miles <= 150:
        return 10
    if miles <= 500:
        return 25
    return 50


def _segment_miles(marks, total):
    """Each checkpoint 'owns' the stretch halfway to its neighbours."""
    mids = [(a + b) / 2 for a, b in zip(marks, marks[1:])]
    edges = [0.0] + mids + [total]
    return [edges[i + 1] - edges[i] for i in range(len(marks))]


def _rank_key(r):
    m = r["miles_by_level"]
    return (m["no_travel"], m["severe"], m["high"], r["avg_risk"], r["duration_s"])


def plan_trip(origin, destination, depart, load_lb, interval=None):
    o, d = providers.geocode(origin), providers.geocode(destination)
    raw = providers.fetch_routes(o, d)

    prepared = []
    for rt in raw:
        step = interval or auto_interval(rt["miles"])
        marks = geo.sample_route(rt["coords"], rt["miles"], step)
        prepared.append((rt, step, marks))

    flat = [(lat, lon) for _, _, marks in prepared for _, lat, lon in marks]
    series = providers.fetch_hourly(flat)

    routes, cursor = [], 0
    for idx, (rt, step, marks) in enumerate(prepared):
        weights = _segment_miles([m for m, _, _ in marks], rt["miles"])
        by_level = {name: 0.0 for name in risk.LEVELS}
        weighted, checkpoints, outside = 0.0, [], False

        for k, (mile, lat, lon) in enumerate(marks):
            eta = geo.eta_at(depart, rt["duration_s"], mile, rt["miles"])
            wind, rain, snow, in_range = providers.weather_at(series[cursor + k], eta)
            outside = outside or not in_range
            level, reasons = risk.classify(wind, rain, snow, load_lb)
            by_level[risk.LEVELS[level]] += weights[k]
            weighted += level * weights[k]
            checkpoints.append(
                {
                    "mile": round(mile, 1),
                    "lat": lat,
                    "lon": lon,
                    "eta": eta.isoformat(),
                    "wind_mph": round(wind, 1),
                    "rain_in_hr": round(rain, 2),
                    "snow_in_hr": round(snow, 2),
                    "risk": risk.LEVELS[level],
                    "risk_level": level,
                    "reasons": reasons,
                }
            )
        cursor += len(marks)

        corridor_step = max(CORRIDOR_STEP, rt["miles"] / MAX_CORRIDOR_POINTS)
        corridor = [[lat, lon] for _, lat, lon in geo.sample_route(rt["coords"], rt["miles"], corridor_step)]
        worst = max(c["risk_level"] for c in checkpoints)
        routes.append(
            {
                "id": idx,
                "miles": round(rt["miles"], 1),
                "duration_s": round(rt["duration_s"]),
                "arrival": (depart + timedelta(seconds=rt["duration_s"])).isoformat(),
                "interval_miles": step,
                "kind": rt["kind"],
                "geometry": geo.thin(rt["coords"], 800),
                "corridor": corridor,
                "checkpoints": checkpoints,
                "miles_by_level": {k: round(v, 1) for k, v in by_level.items()},
                "avg_risk": round(weighted / rt["miles"], 3) if rt["miles"] else 0,
                "worst_risk": risk.LEVELS[worst],
                "forecast_beyond_range": outside,
            }
        )

    best = min(routes, key=_rank_key)
    for r in routes:
        r["recommended"] = r is best
    best["reason"] = _explain(best, routes)
    return {
        "origin": o,
        "destination": d,
        "departure": depart.isoformat(),
        "load_weight": load_lb,
        "routes": routes,
        "recommended_id": best["id"],
    }


def _explain(best, routes):
    if len(routes) == 1:
        return "Only one route was available."
    others = [r for r in routes if r is not best]
    m = best["miles_by_level"]
    for label, key in (("no-travel", "no_travel"), ("severe", "severe"), ("high-risk", "high")):
        worst_other = min(r["miles_by_level"][key] for r in others)
        if m[key] < worst_other:
            return f"Fewest {label} miles ({m[key]} vs {worst_other} on the next best route)."
    if all(best["avg_risk"] < r["avg_risk"] for r in others):
        return "Same exposure to bad weather as the others, but lowest average risk."
    return "Weather exposure is equal across routes, so the fastest one wins."
