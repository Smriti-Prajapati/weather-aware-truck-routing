"""Thin wrappers over the free third-party APIs: Nominatim, OSRM, Open-Meteo."""
import hashlib
import logging
import math
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests
from django.conf import settings
from django.core.cache import cache

TIMEOUT = 20
log = logging.getLogger(__name__)


class PlanError(Exception):
    pass


class ServiceError(Exception):
    """An outside service (geocoding, routing, weather) failed or refused the request."""

    def __init__(self, service):
        super().__init__(f"The {service} service is unavailable right now. Please try again in a moment.")
        self.service = service


def _get(service, url, retries=1, timeout=TIMEOUT, **kwargs):
    """GET with a short retry on rate limits / gateway errors. Logs the cause for debugging."""
    for attempt in range(retries + 1):
        try:
            r = requests.get(url, timeout=timeout, **kwargs)
            daily = "Daily" in (getattr(r, "text", "") or "")[:300] if getattr(r, "status_code", 200) == 429 else False
            if getattr(r, "status_code", 200) in (429, 502, 503, 504) and attempt < retries and not daily:
                log.warning("%s returned %s, retrying", service, r.status_code)
                time.sleep(1.5)
                continue
            r.raise_for_status()
            return r
        except requests.RequestException as exc:
            body = (getattr(getattr(exc, "response", None), "text", "") or "")[:200]
            log.warning("%s request failed (attempt %d): %s %s", service, attempt + 1, exc, body)
    raise ServiceError(service)


def _nominatim(query):
    try:
        r = _get(
            "geocoding",
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "json", "limit": 1, "countrycodes": "us,ca,mx"},
            headers={"User-Agent": settings.NOMINATIM_USER_AGENT},
        )
    except ServiceError:
        return None  # fall back to Photon
    data = r.json()
    if not data:
        return None
    return {"lat": float(data[0]["lat"]), "lon": float(data[0]["lon"]), "name": data[0]["display_name"]}


def _photon(query):
    r = _get("geocoding", "https://photon.komoot.io/api/", params={"q": query, "limit": 1, "lang": "en"})
    feats = r.json().get("features", [])
    if not feats:
        return None
    lon, lat = feats[0]["geometry"]["coordinates"]
    props = feats[0].get("properties", {})
    name = ", ".join(x for x in (props.get("name"), props.get("state"), props.get("country")) if x)
    return {"lat": float(lat), "lon": float(lon), "name": name or query}


def geocode(query):
    key = "geo:" + hashlib.md5(query.lower().encode()).hexdigest()
    hit = cache.get(key)
    if hit:
        return hit
    res = _nominatim(query) or _photon(query)
    if not res:
        raise PlanError(f"Couldn't find a location for '{query}'.")
    cache.set(key, res, 86400)
    return res


def _osrm(points, alternatives=False):
    path = ";".join(f"{lon},{lat}" for lat, lon in points)
    r = _get(
        "routing",
        f"https://router.project-osrm.org/route/v1/driving/{path}",
        params={"alternatives": 3 if alternatives else "false", "overview": "full", "geometries": "geojson", "steps": "false"},
    )
    body = r.json()
    if body.get("code") != "Ok":
        return []
    return [
        {
            "coords": [(lat, lon) for lon, lat in rt["geometry"]["coordinates"]],
            "miles": rt["distance"] / 1609.344,
            "duration_s": rt["duration"],
            "kind": "alternative" if alternatives else "detour",
        }
        for rt in body.get("routes", [])
    ]


def _is_duplicate(rt, others):
    return any(
        abs(rt["miles"] - o["miles"]) / o["miles"] < 0.02 and abs(rt["duration_s"] - o["duration_s"]) / o["duration_s"] < 0.02
        for o in others
    )


def _detours(o, d, existing, needed):
    """OSRM often returns fewer than 3 alternatives. Route via points pushed to either side of
    the straight line between the endpoints to get distinct options, dropping duplicates and
    silly detours (over 1.6x the shortest route)."""
    mid_lat, mid_lon = (o["lat"] + d["lat"]) / 2, (o["lon"] + d["lon"]) / 2
    dy, dx = d["lat"] - o["lat"], d["lon"] - o["lon"]
    norm = math.hypot(dx, dy) or 1.0
    px, py = -dy / norm, dx / norm  # unit vector perpendicular to the trip direction
    shortest = min(r["miles"] for r in existing)
    found = []
    for scale in (0.10, -0.10, 0.20, -0.20):
        if len(found) >= needed:
            break
        via = (mid_lat + py * norm * scale, mid_lon + px * norm * scale)
        try:
            cands = _osrm([(o["lat"], o["lon"]), via, (d["lat"], d["lon"])])
        except ServiceError:
            continue
        if cands and cands[0]["miles"] <= shortest * 1.6 and not _is_duplicate(cands[0], existing + found):
            found.append(cands[0])
    return found


def fetch_routes(o, d, limit=3):
    """Up to `limit` distinct driving routes, as dicts with (lat, lon) coords."""
    routes = _osrm([(o["lat"], o["lon"]), (d["lat"], d["lon"])], alternatives=True)
    if not routes:
        raise PlanError("No drivable route found between those locations.")
    if len(routes) < limit:
        routes += _detours(o, d, routes, limit - len(routes))
    return routes[:limit]


_HOURLY = "wind_speed_10m,rain,snowfall"


def _store(item):
    h = item["hourly"]
    t0 = datetime.fromisoformat(h["time"][0]).replace(tzinfo=timezone.utc)
    clean = lambda xs: [x or 0.0 for x in xs]
    return {"t0": t0, "wind": clean(h["wind_speed_10m"]), "rain": clean(h["rain"]), "snow": clean(h["snowfall"])}


def _metno_series(lat, lon):
    """Backup forecast from met.no, converted to the same hourly shape as the Open-Meteo data.

    met.no gives wind in m/s and liquid-equivalent precipitation in mm, and does not separate
    snow, so precipitation at or below 0.5 C is treated as snow at a 10:1 snow-to-water ratio.
    """
    r = _get(
        "weather",
        "https://api.met.no/weatherapi/locationforecast/2.0/compact",
        retries=1,
        timeout=10,
        params={"lat": f"{lat:.4f}", "lon": f"{lon:.4f}"},
        headers={"User-Agent": settings.NOMINATIM_USER_AGENT},
    )
    ts = r.json()["properties"]["timeseries"]
    times = [datetime.fromisoformat(t["time"].replace("Z", "+00:00")) for t in ts]
    t0 = times[0].replace(minute=0, second=0, microsecond=0)
    wind, rain, snow = [], [], []
    j = 0
    for h in range(168):
        when = t0 + timedelta(hours=h)
        if when > times[-1]:
            break
        while j + 1 < len(times) and times[j + 1] <= when:
            j += 1
        data = ts[j]["data"]
        details = data["instant"]["details"]
        if "next_1_hours" in data:
            mm = data["next_1_hours"]["details"].get("precipitation_amount", 0.0)
        elif "next_6_hours" in data:
            mm = data["next_6_hours"]["details"].get("precipitation_amount", 0.0) / 6
        else:
            mm = 0.0
        wind.append(details.get("wind_speed", 0.0) * 2.23694)
        if details.get("air_temperature", 5.0) <= 0.5:
            rain.append(0.0)
            snow.append(mm / 25.4 * 10)
        else:
            rain.append(mm / 25.4)
            snow.append(0.0)
    return {"t0": t0, "wind": wind, "rain": rain, "snow": snow}


def fetch_hourly(points):
    """Hourly forecasts for (lat, lon) points, aligned with the input list. Cached ~30 min.

    Open-Meteo is the primary source. If it refuses or fails, met.no is used for those points.
    """
    keys = [f"wx:{lat:.2f},{lon:.2f}" for lat, lon in points]
    found = cache.get_many(set(keys))
    missing = list({k: p for k, p in zip(keys, points) if k not in found}.items())
    for i in range(0, len(missing), 50):
        chunk = missing[i : i + 50]
        try:
            if cache.get("openmeteo_down"):
                raise ServiceError("weather")
            r = _get(
                "weather",
                "https://api.open-meteo.com/v1/forecast",
                retries=1,
                timeout=10,
                params={
                    "latitude": ",".join(f"{p[0]:.2f}" for _, p in chunk),
                    "longitude": ",".join(f"{p[1]:.2f}" for _, p in chunk),
                    "hourly": _HOURLY,
                    "wind_speed_unit": "mph",
                    "precipitation_unit": "inch",
                    "forecast_days": 7,
                    "timezone": "GMT",
                },
            )
            body = r.json()
            items = body if isinstance(body, list) else [body]
            series = [_store(item) for item in items]
        except ServiceError:
            cache.set("openmeteo_down", True, 900)  # skip it for 15 minutes
            log.warning("Open-Meteo unavailable, falling back to met.no for %d points", len(chunk))
            with ThreadPoolExecutor(max_workers=8) as pool:
                series = list(pool.map(lambda kp: _metno_series(*kp[1]), chunk))
        for (k, _), s in zip(chunk, series):
            found[k] = s
            cache.set(k, s, 1800)
    return [found[k] for k in keys]


def weather_at(series, when):
    """(wind, rain, snow, in_forecast_range) for a UTC datetime."""
    idx = round((when - series["t0"]).total_seconds() / 3600)
    ok = 0 <= idx < len(series["wind"])
    idx = min(max(idx, 0), len(series["wind"]) - 1)
    return series["wind"][idx], series["rain"][idx], series["snow"][idx], ok