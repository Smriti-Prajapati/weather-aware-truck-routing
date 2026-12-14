import { useEffect, useRef, useState } from "react";
import { fetchHeatmap, planTrip } from "./api.js";
import MapView from "./MapView.jsx";
import { COLOR, LABEL, LEVELS, ROUTE_COLOR, fmtDuration, fmtTime } from "./risk.js";

const defaultDeparture = () => {
  const d = new Date(Date.now() + 3600e3);
  d.setMinutes(0, 0, 0);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`;
};

function RiskBar({ miles, total }) {
  return (
    <div className="riskbar" title="Miles by risk level">
      {LEVELS.map((l) =>
        miles[l] > 0 ? <span key={l} style={{ flex: miles[l] / total, background: COLOR[l] }} /> : null
      )}
    </div>
  );
}

function RouteCard({ route, active, onClick }) {
  const m = route.miles_by_level;
  return (
    <button className={`route ${active ? "active" : ""}`} onClick={onClick}>
      <div className="route-head">
        <i style={{ background: ROUTE_COLOR[route.id % 3] }} />
        <strong>Route {route.id + 1}</strong>
        {route.kind === "detour" && <small className="kind">via detour</small>}
        {route.recommended && <em className="badge">Recommended</em>}
      </div>
      <div className="route-meta">
        {route.miles} mi, {fmtDuration(route.duration_s)}, arrive {fmtTime(route.arrival)}
      </div>
      <RiskBar miles={m} total={route.miles} />
      <div className="route-meta">
        Worst: <b style={{ color: COLOR[route.worst_risk] }}>{LABEL[route.worst_risk]}</b>. Severe {m.severe} mi,
        no travel {m.no_travel} mi, high {m.high} mi. Avg risk {route.avg_risk.toFixed(2)}/4.
      </div>
      {route.recommended && route.reason && <div className="why">{route.reason}</div>}
      {route.forecast_beyond_range && (
        <div className="warn">Some ETAs fall past the 7-day forecast; the last known hour was used.</div>
      )}
    </button>
  );
}

export default function App() {
  const [form, setForm] = useState({ origin: "", destination: "", departure: defaultDeparture(), weight: 35000, interval: "auto" });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [selected, setSelected] = useState(0);
  const [heat, setHeat] = useState(null);
  const [heatLoading, setHeatLoading] = useState(false);
  const [hour, setHour] = useState(0);
  const [showHeat, setShowHeat] = useState(true);
  const heatCache = useRef({});

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    heatCache.current = {};
    try {
      const data = await planTrip(form);
      setResult(data);
      setSelected(data.recommended_id);
      setHour(0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!result) return;
    const route = result.routes[selected];
    const cached = heatCache.current[selected];
    if (cached) return setHeat(cached);
    let stale = false;
    setHeatLoading(true);
    fetchHeatmap(route, result.departure, result.load_weight)
      .then((h) => {
        heatCache.current[selected] = h;
        if (!stale) setHeat(h);
      })
      .catch(() => !stale && setHeat(null))
      .finally(() => !stale && setHeatLoading(false));
    return () => {
      stale = true;
    };
  }, [result, selected]);

  const route = result?.routes[selected];
  const hourLabel = heat ? fmtTime(new Date(new Date(heat.start).getTime() + hour * 3600e3).toISOString()) : "";

  return (
    <div className="app">
      <aside className="panel">
        <h1>Weather-aware truck routing</h1>
        <form onSubmit={submit}>
          <label>Origin<input required value={form.origin} onChange={set("origin")} placeholder="Chicago, IL" /></label>
          <label>Destination<input required value={form.destination} onChange={set("destination")} placeholder="Denver, CO" /></label>
          <div className="row">
            <label>Departure<input required type="datetime-local" value={form.departure} onChange={set("departure")} /></label>
            <label>Load (lb)<input required type="number" min="1" max="200000" value={form.weight} onChange={set("weight")} /></label>
          </div>
          <label>Checkpoint spacing
            <select value={form.interval} onChange={set("interval")}>
              <option value="auto">Automatic</option>
              <option value="10">Every 10 miles</option>
              <option value="25">Every 25 miles</option>
              <option value="50">Every 50 miles</option>
            </select>
          </label>
          <button className="go" disabled={loading}>{loading ? "Checking weather along 3 routes..." : "Find safest route"}</button>
        </form>
        {error && <div className="error" role="alert">{error}</div>}

        {result && (
          <>
            <h2>Routes</h2>
            {result.routes.map((r) => (
              <RouteCard key={r.id} route={r} active={r.id === selected} onClick={() => setSelected(r.id)} />
            ))}
            <h2>Route {selected + 1} checkpoints</h2>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Mile</th><th>ETA</th><th>Wind</th><th>Rain</th><th>Snow</th><th>Risk</th></tr></thead>
                <tbody>
                  {route.checkpoints.map((c, i) => (
                    <tr key={i}>
                      <td>{c.mile}</td><td>{fmtTime(c.eta)}</td><td>{c.wind_mph}</td><td>{c.rain_in_hr}</td><td>{c.snow_in_hr}</td>
                      <td><span className="chip" style={{ background: COLOR[c.risk] }}>{LABEL[c.risk]}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
        {!result && !loading && <p className="hint">Enter a trip to compare three routes by the weather the truck will actually meet, hour by hour.</p>}
      </aside>

      <main className="stage">
        <MapView result={result} selected={selected} heat={heat} hour={hour} showHeat={showHeat} onSelect={setSelected} />
        {result && (
          <div className="slider">
            <label className="toggle"><input type="checkbox" checked={showHeat} onChange={(e) => setShowHeat(e.target.checked)} /> Weather heatmap</label>
            <input type="range" min="0" max="48" value={hour} disabled={!heat} onChange={(e) => setHour(Number(e.target.value))} aria-label="Forecast hour" />
            <span>{heatLoading ? "Loading forecast..." : `+${hour}h, ${hourLabel}`}</span>
          </div>
        )}
      </main>
    </div>
  );
}
