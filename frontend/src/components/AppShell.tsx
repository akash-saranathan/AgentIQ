import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { fetchHealth, type HealthResponse } from "../api/health";
import { TABS } from "../types/tabs";
import { DemoReset } from "./DemoReset";
import { StatusPill, type Tone } from "./shared";

export const BRAND_NAME = "Meridian Bank";
export const PLATFORM_NAME = "AgentIQ Agent Evaluation Platform";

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

  return (
    <div className="app">
      <a className="skip-link" href="#main">Skip to content</a>
      <header className="app-header">
        <div className="app-header__brand">
          <span className="app-header__logo" aria-hidden="true">AQ</span>
          <div>
            <div className="app-header__name">{PLATFORM_NAME}</div>
            <div className="app-header__sub">{BRAND_NAME} · Retail banking</div>
          </div>
        </div>
        <div className="app-header__meta">
          <StatusPill tone={apiStatus.tone}>{apiStatus.text}</StatusPill>
        </div>
      </header>
      <div className="app-body">
        <div className="sidebar">
        <nav aria-label="Primary">
          <ol className="sidebar__list">
            {TABS.map((tab, index) => (
              <li key={tab.path}>
                <NavLink to={tab.path} className="sidebar__link">
                  <span className="sidebar__index" aria-hidden="true">{index + 1}</span>
                  {tab.label}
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
