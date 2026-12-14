import unittest
from datetime import datetime, timezone

from routing import geo, risk


class ClassifyTests(unittest.TestCase):
    def lvl(self, wind=0, rain=0, snow=0, load=10000):
        return risk.LEVELS[risk.classify(wind, rain, snow, load)[0]]

    def test_wind_bands(self):
        self.assertEqual(self.lvl(wind=24.9), "low")
        self.assertEqual(self.lvl(wind=25), "moderate")
        self.assertEqual(self.lvl(wind=35), "high")
        self.assertEqual(self.lvl(wind=45), "severe")
        self.assertEqual(self.lvl(wind=55), "no_travel")

    def test_rain_and_snow_edges(self):
        self.assertEqual(self.lvl(rain=1.0), "severe")
        self.assertEqual(self.lvl(rain=1.01), "no_travel")
        self.assertEqual(self.lvl(snow=3.0), "severe")
        self.assertEqual(self.lvl(snow=3.1), "no_travel")
        self.assertEqual(self.lvl(snow=0.5), "moderate")

    def test_load_rules(self):
        self.assertEqual(self.lvl(wind=50, load=30000), "severe")
        self.assertEqual(self.lvl(wind=50, load=30001), "no_travel")
        self.assertEqual(self.lvl(wind=40, load=40000), "high")
        self.assertEqual(self.lvl(wind=40, load=40001), "severe")
        self.assertEqual(self.lvl(wind=60, load=1), "no_travel")

    def test_worst_condition_wins(self):
        self.assertEqual(self.lvl(wind=26, rain=0.3, snow=0.1), "high")


class GeoTests(unittest.TestCase):
    def test_sampling_hits_start_end_and_steps(self):
        coords = [(40.0, -100.0), (40.0, -99.0), (40.0, -98.0)]
        pts = geo.sample_route(coords, 100, 25)
        self.assertEqual([p[0] for p in pts], [0, 25, 50, 75, 100])
        self.assertAlmostEqual(pts[-1][2], -98.0, places=3)

    def test_eta_is_linear(self):
        t = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(geo.eta_at(t, 7200, 50, 100).hour, 1)


# ---- end-to-end flow with the three external services faked ----
import json
from unittest import mock

from django.core.cache import cache
from django.test import Client

HOURS = 168


class FakeResp:
    def __init__(self, data):
        self._d = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._d


def fake_get(url, params=None, headers=None, timeout=None):
    if "nominatim" in url:
        city = {"chicago": (41.88, -87.63), "denver": (39.74, -104.99)}[params["q"].split(",")[0].lower()]
        return FakeResp([{"lat": str(city[0]), "lon": str(city[1]), "display_name": params["q"]}])
    if "osrm" in url:
        pts = [tuple(map(float, p.split(","))) for p in url.rsplit("/", 1)[1].split(";")]
        coords = [list(p) for p in pts]
        if len(pts) == 2:
            coords = [pts[0], [-95.0, 40.5], pts[1]]
            dist = 1.6e6
        else:  # detour via point: longer the further it is from the straight line
            dist = 1.6e6 * (1 + abs(pts[1][1] - 40.8) / 12)
        route = {"distance": dist, "duration": dist / 25, "geometry": {"coordinates": [list(c) for c in coords]}}
        return FakeResp({"code": "Ok", "routes": [route]})
    lats = [float(x) for x in params["latitude"].split(",")]
    lons = [float(x) for x in params["longitude"].split(",")]
    items = []
    for lat, lon in zip(lats, lons):
        times = [f"2026-12-14T{h % 24:02d}:00" if h < 24 else f"2026-12-{14 + h // 24}T{h % 24:02d}:00" for h in range(HOURS)]
        items.append({"hourly": {
            "time": times,
            "wind_speed_10m": [50.0 if lon < -100 else 20.0] * HOURS,
            "rain": [0.0] * HOURS,
            "snowfall": [None] * HOURS,
        }})
    return FakeResp(items if len(items) > 1 else items[0])


class EndToEndTests(unittest.TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()

    def post(self, path, body):
        return self.client.post(path, json.dumps(body), content_type="application/json")

    def test_plan_and_heatmap(self):
        with mock.patch("routing.providers.requests.get", fake_get):
            res = self.post("/api/plan/", {"origin": "Chicago, IL", "destination": "Denver, CO",
                                           "departure": "2026-12-14T12:00:00Z", "load_weight": 35000, "interval": 50})
            self.assertEqual(res.status_code, 200, res.content)
            data = res.json()
            self.assertEqual(len(data["routes"]), 3)
            for r in data["routes"]:
                self.assertEqual(r["checkpoints"][0]["mile"], 0)
                self.assertAlmostEqual(r["checkpoints"][-1]["mile"], r["miles"], places=0)
                self.assertAlmostEqual(sum(r["miles_by_level"].values()), r["miles"], delta=0.5)
            # 35k lb at 50 mph wind west of -100 lon => no_travel there
            self.assertGreater(data["routes"][0]["miles_by_level"]["no_travel"], 0)
            self.assertTrue(any(r["recommended"] for r in data["routes"]))
            self.assertEqual(sum(r["recommended"] for r in data["routes"]), 1)

            # 25k lb: same wind is only "severe"
            light = self.post("/api/plan/", {"origin": "Chicago, IL", "destination": "Denver, CO",
                                             "departure": "2026-12-14T12:00:00Z", "load_weight": 25000}).json()
            self.assertEqual(light["routes"][0]["miles_by_level"]["no_travel"], 0)
            self.assertGreater(light["routes"][0]["miles_by_level"]["severe"], 0)

            hm = self.post("/api/heatmap/", {"points": data["routes"][0]["corridor"], "start": data["departure"],
                                             "load_weight": 35000}).json()
            self.assertEqual(len(hm["levels"]), 49)
            self.assertEqual(len(hm["levels"][0]), len(data["routes"][0]["corridor"]))

    def test_bad_input(self):
        self.assertEqual(self.post("/api/plan/", {"origin": "x"}).status_code, 400)
        self.assertEqual(self.post("/api/plan/", {"origin": "a", "destination": "b", "departure": "nope",
                                                  "load_weight": 1}).status_code, 400)
        self.assertEqual(self.post("/api/plan/", {"origin": "a", "destination": "b",
                                                  "departure": "2026-12-14T12:00:00Z", "load_weight": -5}).status_code, 400)
