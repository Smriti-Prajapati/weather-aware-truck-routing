import json
from datetime import datetime, timedelta, timezone

import requests
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import planner, providers, risk


def _parse_time(value):
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _load(value):
    load = float(value)
    if not 0 < load <= 200000:
        raise ValueError("Load weight must be between 1 and 200,000 lb.")
    return load


def _guarded(fn):
    @csrf_exempt
    @require_POST
    def wrapper(request):
        try:
            data = json.loads(request.body or "{}")
            return JsonResponse(fn(data))
        except (KeyError, ValueError, TypeError) as exc:
            return JsonResponse({"error": f"Invalid input: {exc}"}, status=400)
        except providers.PlanError as exc:
            return JsonResponse({"error": str(exc)}, status=422)
        except providers.ServiceError as exc:
            return JsonResponse({"error": str(exc)}, status=502)
        except requests.RequestException:
            return JsonResponse({"error": "A routing or weather service is unavailable. Try again shortly."}, status=502)

    return wrapper


@_guarded
def plan(data):
    interval = int(data.get("interval") or 0) or None
    if interval and interval not in planner.VALID_INTERVALS:
        raise ValueError("interval must be 10, 25 or 50 miles")
    origin, dest = str(data["origin"]).strip(), str(data["destination"]).strip()
    if not origin or not dest:
        raise ValueError("origin and destination are required")
    return planner.plan_trip(origin, dest, _parse_time(data["departure"]), _load(data["load_weight"]), interval)


@_guarded
def heatmap(data):
    """Risk level per corridor point for each hour 0-48 after `start`."""
    points = [(float(a), float(b)) for a, b in data["points"]][:80]
    start = _parse_time(data["start"])
    load = _load(data["load_weight"])
    series = providers.fetch_hourly(points)
    frames = []
    for h in range(49):
        when = start + timedelta(hours=h)
        row = []
        for s in series:
            wind, rain, snow, _ = providers.weather_at(s, when)
            row.append(risk.classify(wind, rain, snow, load)[0])
        frames.append(row)
    return {"start": start.isoformat(), "points": points, "levels": frames}


@csrf_exempt
def health(request):
    return JsonResponse({"ok": True})


def diag(request):
    """Shows what each outside service answers to this server. Handy when a host is being blocked."""
    probes = {
        "weather": ("https://api.open-meteo.com/v1/forecast",
                    {"latitude": "41.14", "longitude": "-104.82", "hourly": "wind_speed_10m", "forecast_days": 1}),
        "routing": ("https://router.project-osrm.org/route/v1/driving/-104.82,41.14;-111.89,40.76", {"overview": "false"}),
        "geocoding": ("https://nominatim.openstreetmap.org/search", {"q": "Cheyenne, WY", "format": "json", "limit": 1}),
        "backup_weather_metno": ("https://api.met.no/weatherapi/locationforecast/2.0/compact", {"lat": "41.1400", "lon": "-104.8200"}),
        "backup_weather_nws": ("https://api.weather.gov/points/41.14,-104.82", {}),
    }
    out = {}
    for name, (url, params) in probes.items():
        try:
            r = requests.get(url, params=params, headers={"User-Agent": settings.NOMINATIM_USER_AGENT}, timeout=15)
            out[name] = {"status": r.status_code, "body": r.text[:150]}
        except requests.RequestException as exc:
            out[name] = {"error": str(exc)}
    return JsonResponse(out)