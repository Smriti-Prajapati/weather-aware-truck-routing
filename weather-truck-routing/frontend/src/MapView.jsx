import { useEffect, useRef } from "react";
import L from "leaflet";
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from "react-leaflet";
import { COLOR, HEAT_WEIGHT, ROUTE_COLOR, fmtTime } from "./risk.js";

function FitBounds({ routes }) {
  const map = useMap();
  useEffect(() => {
    if (!routes.length) return;
    const pts = routes.flatMap((r) => r.geometry);
    map.fitBounds(L.latLngBounds(pts), { padding: [40, 40] });
  }, [routes, map]);
  return null;
}

function HeatLayer({ heat, hour }) {
  const map = useMap();
  const layer = useRef(null);

  const toPoints = (h) =>
    heat.points.map(([lat, lon], i) => [lat, lon, HEAT_WEIGHT[heat.levels[h][i]]]);

  useEffect(() => {
    let cancelled = false;
    window.L = L;
    import("leaflet.heat").then(() => {
      if (cancelled) return;
      layer.current = L.heatLayer(toPoints(hour), {
        radius: 38,
        blur: 30,
        max: 1,
        minOpacity: 0.35,
        gradient: { 0.2: "#2f9e6b", 0.45: "#e0b61f", 0.7: "#e8802a", 0.9: "#d23a3a", 1: "#5b1d6b" },
      }).addTo(map);
    });
    return () => {
      cancelled = true;
      if (layer.current) map.removeLayer(layer.current);
      layer.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [heat, map]);

  // slider moves only swap the point data, so scrubbing stays cheap
  useEffect(() => {
    if (layer.current) layer.current.setLatLngs(toPoints(hour));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hour]);

  return null;
}

const pin = (label) =>
  L.divIcon({ className: "pin", html: `<span>${label}</span>`, iconSize: [26, 26], iconAnchor: [13, 13] });

export default function MapView({ result, selected, heat, hour, showHeat, onSelect }) {
  const routes = result?.routes ?? [];
  const current = routes[selected];

  return (
    <MapContainer center={[39.5, -98.5]} zoom={4} className="map" preferCanvas>
      <TileLayer
        attribution="&copy; OpenStreetMap contributors"
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <FitBounds routes={routes} />

      {routes.map((r) => (
        <Polyline
          key={r.id}
          positions={r.geometry}
          pathOptions={{
            color: ROUTE_COLOR[r.id % 3],
            weight: r.id === selected ? 7 : 4,
            opacity: r.id === selected ? 0.9 : 0.5,
            dashArray: r.id === selected ? null : "8 8",
          }}
          eventHandlers={{ click: () => onSelect(r.id) }}
        />
      ))}

      {current?.checkpoints.map((c, i) => (
        <CircleMarker
          key={`${current.id}-${i}`}
          center={[c.lat, c.lon]}
          radius={7}
          pathOptions={{ color: "#fff", weight: 2, fillColor: COLOR[c.risk], fillOpacity: 1 }}
        >
          <Popup>
            <strong>Mile {c.mile}</strong> &middot; {fmtTime(c.eta)}
            <br />
            Risk: {c.risk.replace("_", " ")}
            <br />
            Wind {c.wind_mph} mph, rain {c.rain_in_hr} in/hr, snow {c.snow_in_hr} in/hr
            {c.reasons.length > 0 && <div className="reasons">{c.reasons.join("; ")}</div>}
          </Popup>
        </CircleMarker>
      ))}

      {result && (
        <>
          <Marker position={[result.origin.lat, result.origin.lon]} icon={pin("A")} />
          <Marker position={[result.destination.lat, result.destination.lon]} icon={pin("B")} />
        </>
      )}

      {showHeat && heat && <HeatLayer heat={heat} hour={hour} />}
    </MapContainer>
  );
}
