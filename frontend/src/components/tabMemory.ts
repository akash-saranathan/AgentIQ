// BUG-003: each sidebar link returns to where its tab was left. Several tabs keep their selection in the address
// (Live Testing ?batch=&run=, Trace & Evaluation ?conversation=, Annotation ?case=); a plain sidebar link dropped it,
// so a running test looked stopped and a chosen conversation was gone. The last address of each tab is kept for this
// browser tab only (sessionStorage), so a reload keeps it and a new browser tab starts clean.

const KEY = "agentiq.tabLocations";

export type TabLocations = Record<string, string>;

export function loadTabLocations(): TabLocations {
  try {
    const parsed: unknown = JSON.parse(window.sessionStorage.getItem(KEY) ?? "{}");
    if (!parsed || typeof parsed !== "object") return {};
    // Only query strings are kept, so a stored value can never send the link to another path or site.
    return Object.fromEntries(Object.entries(parsed).filter(([, v]) => typeof v === "string" && (v === "" || v.startsWith("?"))));
  } catch {
    return {};
  }
}

export function saveTabLocations(locations: TabLocations) {
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify(locations));
  } catch {
    // Storage can be blocked; the links then open each tab fresh, as before.
  }
}

/** After Reset demo data the remembered selections point at deleted records. */
export function forgetTabLocations() {
  try {
    window.sessionStorage.removeItem(KEY);
  } catch {
    // Nothing to forget.
  }
}
