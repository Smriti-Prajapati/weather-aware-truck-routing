const BASE = import.meta.env.VITE_API_URL || "";

async function post(path, body) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 120000);
  try {
    const res = await fetch(`${BASE}/api/${path}/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: ctrl.signal,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Something went wrong. Try again.");
    return data;
  } catch (err) {
    if (err.name === "AbortError") {
      throw new Error("The server took too long to respond. It may be waking up, so please try again.");
    }
    if (err instanceof TypeError) {
      throw new Error("Can't reach the server. Check your connection, or try again in a minute.");
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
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