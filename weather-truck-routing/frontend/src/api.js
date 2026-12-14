const BASE = import.meta.env.VITE_API_URL || "";

async function post(path, body) {
  const res = await fetch(`${BASE}/api/${path}/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Something went wrong. Try again.");
  return data;
}

export const planTrip = (form) =>
  post("plan", {
    origin: form.origin,
    destination: form.destination,
    departure: new Date(form.departure).toISOString(),
    load_weight: Number(form.weight),
    interval: form.interval === "auto" ? null : Number(form.interval),
  });

export const fetchHeatmap = (route, start, weight) =>
  post("heatmap", { points: route.corridor, start, load_weight: weight });
