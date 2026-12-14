# Weather-aware truck routing

React + Django app that compares three driving routes for a truck and recommends the one
with the least dangerous weather, given departure time and load weight.

## How it works

1. **Geocoding**: Nominatim (OpenStreetMap).
2. **Routes**: OSRM public server alternatives. OSRM often returns fewer than 3, so any gap is
   filled with detours routed via points pushed to either side of the straight line; duplicates and
   detours over 1.6x the shortest route are dropped (shown as "via detour" in the UI).
3. **Checkpoints**: points every 10, 25 or 50 miles along each route (automatic by default:
   10 mi for trips up to 150 mi, 25 mi up to 500 mi, 50 mi beyond). Each gets an ETA from
   departure time plus the route's duration, assuming a constant average speed.
4. **Weather**: Open-Meteo hourly forecast (wind mph, rain in/hr, snowfall in/hr) at the hour
   closest to each checkpoint's ETA. Forecasts are cached for 30 minutes per ~1 km grid cell.
5. **Risk**: `backend/routing/risk.py` applies the threshold table, takes the worst of
   wind/rain/snow, then applies the load rules (they only ever raise the level).
6. **Recommendation**: each checkpoint owns the stretch halfway to its neighbours, giving
   miles per risk level. Routes are ranked by (no-travel miles, severe miles, high miles,
   mile-weighted average risk, duration), lowest first. No-travel miles come first because
   they are worse than severe.
7. **Heatmap**: the selected route's corridor is sampled every ~25 miles; the backend returns
   the risk level for each point for each of the next 48 hours in one response, so the slider
   only swaps point data on the client and never waits on the network.

## Assumptions

- Open-Meteo `snowfall` is snow depth per hour, used directly against the snow thresholds.
- Rain uses the `rain` variable, so snow water equivalent is not double counted.
- Load rules use "more than" literally: exactly 30,000 lb or 40,000 lb does not escalate.
- ETAs assume constant average speed from OSRM; no traffic, stops or hours-of-service.
- The public OSRM and Nominatim servers are rate limited and meant for light use. For
  production, swap in a paid or self-hosted routing/geocoding service in `providers.py`.

## Run locally

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver          # http://localhost:8000
python manage.py test routing       # risk rules, sampling, and a full plan/heatmap run with faked APIs

# frontend (new terminal)
cd frontend
npm install
npm run dev                         # http://localhost:5173 (proxies /api)
npm test                            # UI flow test (mocked backend)
```

## Deploy

- **Backend (Render/Railway)**: root `backend`, build `pip install -r requirements.txt`,
  start `gunicorn config.wsgi`. Env: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`,
  `ALLOWED_HOSTS=<your-host>`, `CORS_ORIGINS=<frontend url>`.
- **Frontend (Vercel/Netlify)**: root `frontend`, build `npm run build`, output `dist`.
  Env: `VITE_API_URL=<backend url>`.
