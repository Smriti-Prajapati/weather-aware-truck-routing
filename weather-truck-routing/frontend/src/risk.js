export const LEVELS = ["low", "moderate", "high", "severe", "no_travel"];
export const LABEL = { low: "Low", moderate: "Moderate", high: "High", severe: "Severe", no_travel: "No travel" };
export const COLOR = {
  low: "#2f9e6b",
  moderate: "#e0b61f",
  high: "#e8802a",
  severe: "#d23a3a",
  no_travel: "#5b1d6b",
};
export const ROUTE_COLOR = ["#1f6fd1", "#7b5cc4", "#0e8a8a"];
export const HEAT_WEIGHT = [0.15, 0.35, 0.6, 0.85, 1];

export const fmtDuration = (s) => {
  const h = Math.floor(s / 3600);
  const m = Math.round((s % 3600) / 60);
  return h ? `${h}h ${m}m` : `${m}m`;
};
export const fmtTime = (iso) =>
  new Date(iso).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" });
