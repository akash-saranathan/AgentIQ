import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { fetchHealth, type HealthResponse } from "../api/health";
import { TABS } from "../types/tabs";
import { DemoReset } from "./DemoReset";
import { StatusPill, type Tone } from "./shared";
import { loadTabLocations, saveTabLocations } from "./tabMemory";

export const BRAND_NAME = "Meridian Bank";
export const PLATFORM_NAME = "Chase AgentIQ Evaluation Platform";

type ApiState =
  | { kind: "loading" }
  | { kind: "ok"; health: HealthResponse }
  | { kind: "error"; message: string };

function describeApi(state: ApiState): { tone: Tone; text: string } {
  if (state.kind === "loading") return { tone: "neutral", text: "API: checking…" };
  if (state.kind === "error") return { tone: "risk", text: "API: unreachable" };
  if (state.health.status === "ok") return { tone: "ok", text: "API: ok" };
  return { tone: "warn", text: "API: degraded" };
}

/** Persistent header and sidebar around the seven tabs. */
export function AppShell() {
  const [api, setApi] = useState<ApiState>({ kind: "loading" });
  // Each sidebar link brings you back to where its tab was left (BUG-003). The shell re-renders on every navigation,
  // so the links are worked out here from the stored addresses plus the current one; the effect only stores it.
  const location = useLocation();
  const currentTab = TABS.find((t) => location.pathname === t.path)?.path;
  const tabLocations = { ...loadTabLocations(), ...(currentTab ? { [currentTab]: location.search } : {}) };
  useEffect(() => {
    if (currentTab) saveTabLocations({ ...loadTabLocations(), [currentTab]: location.search });
  }, [currentTab, location.search]);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((health) => setApi({ kind: "ok", health }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setApi({ kind: "error", message: error instanceof Error ? error.message : "Unknown error" });
      });
    return () => controller.abort();
  }, []);

  const apiStatus = describeApi(api);
  // The whole left menu can be folded to a narrow strip of numbers, to give the tabs more room.
  const [navOpen, setNavOpen] = useState(true);

  return (
    <div className="app">
      <a className="skip-link" href="#main">Skip to content</a>
      <header className="app-header">
        <div className="app-header__brand">
          <span className="app-header__logo" aria-hidden="true">AQ</span>
          <div>
            <div className="app-header__name">{PLATFORM_NAME}</div>
          </div>
        </div>
        <div className="app-header__meta">
          <StatusPill tone={apiStatus.tone}>{apiStatus.text}</StatusPill>
        </div>
      </header>
      <div className="app-body">
        <div className={`sidebar${navOpen ? "" : " sidebar--collapsed"}`}>
        <button type="button" className="nav-toggle" aria-expanded={navOpen}
          aria-label={navOpen ? "Collapse the menu" : "Expand the menu"}
          onClick={() => setNavOpen((open) => !open)}>
          <span aria-hidden="true">{navOpen ? "‹" : "›"}</span>
        </button>
        <nav aria-label="Primary">
          <ol className="sidebar__list">
            {TABS.map((tab, index) => (
              <li key={tab.path}>
                <NavLink to={{ pathname: tab.path, search: tabLocations[tab.path] ?? "" }} className="sidebar__link">
                  <span className="sidebar__index" aria-hidden="true">{index + 1}</span>
                  <span className="sidebar__label">{tab.label}</span>
                </NavLink>
              </li>
            ))}
          </ol>
        </nav>
        <DemoReset />
        </div>
        <main id="main" className="workspace" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
