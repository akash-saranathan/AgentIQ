import { describe, expect, it } from "vitest";
import { provenance, scenarioName, sourceClassName } from "../api/labels";

describe("provenance labels", () => {
  it("tells every source apart, with the imported flawed trace as a warning", () => {
    expect(provenance({ runtime_mode: "offline_fixture", fixture_label: "historical_bad: imported flawed trace" }))
      .toMatchObject({ text: "Historical flawed trace", tone: "warn" });
    expect(provenance({ runtime_mode: "offline_fixture", fixture_label: "seeded_illustrative: correct payment",
      environment: "manual_demo" }).detail).toMatch(/^Illustrative seeded review case.*Not a live run\.$/);
    expect(provenance({ runtime_mode: "seeded_illustrative", fixture_label: "seeded_illustrative: x SP-0001",
      environment: "simulated_prod" }).detail).toMatch(/simulated production dataset/);
    expect(provenance({ runtime_mode: "live_model", environment: "manual_demo" }).text).toBe("Live chat");
    expect(provenance({ runtime_mode: "live_model", environment: "preprod" }).text).toBe("Live test run");
    expect(provenance({ runtime_mode: "offline_fixture", environment: "preprod" }).text).toBe("Offline replay run");
    expect(provenance({ runtime_mode: "offline_fixture", environment: "manual_demo" }).text).toBe("Offline fixture");
    expect(provenance({}).text).toBe("Unknown source");
  });

  it("names a bare source class, as gold records store it", () => {
    expect(sourceClassName("historical_bad")).toBe("Historical flawed trace");
    expect(sourceClassName("seeded_illustrative")).toBe("Illustrative seeded");
    expect(sourceClassName("live_model")).toBe("Live model");
    expect(sourceClassName("something_new")).toBe("something_new");
  });

  it("names scenarios and falls back to the ID", () => {
    expect(scenarioName("dispute_pending_charge")).toBe("Transaction dispute");
    expect(scenarioName("new_scenario")).toBe("new_scenario");
  });
});
