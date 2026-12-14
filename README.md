# Weather-Aware Truck Routing

A web app that helps a truck driver pick the safest route between two places. You enter where you're going, when you leave and how heavy the load is. It finds three routes, checks the forecast along each one at the time the truck would actually be there, and recommends the route with the least dangerous weather.

**Live app:** https://YOUR-APP.vercel.app
**Walkthrough video:** https://www.loom.com/share/YOUR-VIDEO

Built with React (Vite, Leaflet) and Django.

## What it does

- Takes an origin, destination, departure time and load weight
- Gets up to three routes and shows them all on the map
- Samples weather every 10, 25 or 50 miles (picked automatically by trip length, or by you)
- Works out the ETA at each checkpoint and uses the forecast for that hour
- Rates each checkpoint from Low to No Travel
- Recommends a route and says why
- Shows a weather heatmap along the route with a 0-48 hour slider

## How the risk is worked out

Wind, rain and snow are each rated with the thresholds from the brief, and the worst of the three is used for that checkpoint. Then the load rules apply on top:

- Wind of 55 mph or more is No Travel for any load
- 45-54 mph with a load over 30,000 lb is No Travel
- 35-44 mph with a load over 40,000 lb is Severe

Each checkpoint covers the stretch halfway to its neighbours, which gives miles of road at each risk level for every route. Routes are then compared in this order:

1. Fewest No Travel miles
2. Fewest Severe miles
3. Fewest High miles
4. Lowest average risk
5. Shortest travel time

I put No Travel miles first because it is worse than Severe. The rest follows the brief.

## APIs used

All free, no keys needed:

- **Nominatim** (OpenStreetMap) for turning place names into coordinates
- **OSRM** public server for routes
- **Open-Meteo** for hourly wind, rain and snow forecasts

OSRM often returns only one or two alternatives. When that happens, the app asks for extra routes that pass through a point to the side of the direct line, drops duplicates and very long detours, and labels these "via detour".

## Running it locally

You need Python 3.10+ and Node 18+.

Backend:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver
```

Frontend, in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The dev server forwards `/api` calls to the backend on port 8000.

## Tests

```bash
cd backend && python manage.py test routing
cd frontend && npm test
```

The backend tests cover the risk thresholds and load rules, the checkpoint sampling, and a full plan and heatmap request with the outside APIs mocked. The frontend test covers the main flow with a mocked backend.

