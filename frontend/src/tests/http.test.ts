import { describe, expect, it } from "vitest";
import { failureMessage } from "../api/http";

describe("failure messages", () => {
  it("says the API is unreachable for gateway errors, and never shows a bare status", () => {
    for (const status of [502, 503, 504]) expect(failureMessage(status)).toMatch(/^Could not reach the API/);
    expect(failureMessage(500)).toMatch(/unexpected error \(HTTP 500\)/);
    expect(failureMessage(404)).toBe("Request failed (HTTP 404).");
  });
});
