import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react";
vi.mock("./MapView.jsx", () => ({ default: () => <div data-testid="map" /> }));
import App from "./App.jsx";

const cp = (mile, risk, lvl) => ({ mile, lat: 40, lon: -90, eta: "2026-12-14T12:00:00Z", wind_mph: 10, rain_in_hr: 0, snow_in_hr: 0, risk, risk_level: lvl, reasons: [] });
const route = (id, rec) => ({ id, miles: 100, duration_s: 7200, arrival: "2026-12-14T14:00:00Z", kind: id ? "detour" : "alternative", interval_miles: 50,
  geometry: [[40,-90],[41,-91]], corridor: [[40,-90],[41,-91]], checkpoints: [cp(0,"low",0), cp(50,"severe",3)],
  miles_by_level: { low: 50, moderate: 0, high: 0, severe: 50, no_travel: 0 }, avg_risk: 1.5, worst_risk: "severe",
  forecast_beyond_range: false, recommended: rec, reason: rec ? "Fewest severe miles" : undefined });

afterEach(cleanup);
describe("App", () => {
  it("plans a trip, shows routes and loads the heatmap", async () => {
    const plan = { origin: {lat:1,lon:1}, destination: {lat:2,lon:2}, departure: "2026-12-14T12:00:00Z", load_weight: 35000, recommended_id: 1, routes: [route(0,false), route(1,true), route(2,false)] };
    const heat = { start: plan.departure, points: [[40,-90]], levels: Array(49).fill([2]) };
    global.fetch = vi.fn((url) => Promise.resolve({ ok: true, json: () => Promise.resolve(url.includes("plan") ? plan : heat) }));
    render(<App />);
    fireEvent.change(screen.getByPlaceholderText("Chicago, IL"), { target: { value: "Chicago" } });
    fireEvent.change(screen.getByPlaceholderText("Denver, CO"), { target: { value: "Denver" } });
    fireEvent.click(screen.getByText("Find safest route"));
    await waitFor(() => expect(screen.getByText("Recommended")).toBeTruthy());
    expect(screen.getAllByText(/Route \d/).length).toBeGreaterThanOrEqual(3);
    expect(screen.getByText("Route 2 checkpoints")).toBeTruthy();
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(2));
    // switching route fetches that corridor once, then caches
    fireEvent.click(screen.getAllByText("Route 1")[0]);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(3));
    fireEvent.click(screen.getAllByText("Route 2")[0]);
    expect(global.fetch).toHaveBeenCalledTimes(3);
  });
  it("shows API errors", async () => {
    global.fetch = vi.fn(() => Promise.resolve({ ok: false, json: () => Promise.resolve({ error: "No drivable route" }) }));
    render(<App />);
    fireEvent.change(screen.getByPlaceholderText("Chicago, IL"), { target: { value: "x" } });
    fireEvent.change(screen.getByPlaceholderText("Denver, CO"), { target: { value: "y" } });
    fireEvent.click(screen.getByText("Find safest route"));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("No drivable route"));
  });
});
