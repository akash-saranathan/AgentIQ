import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { TABS } from "../types/tabs";
import { DemoReset } from "./DemoReset";
import { loadTabLocations, saveTabLocations } from "./tabMemory";
import { THEME_OPTIONS, loadTheme, saveTheme, type ThemeChoice } from "./theme";

export const PLATFORM_NAME = "Chase AgentIQ Evaluation Platform";


/** Light, dark, or follow the system (Auto). */
function ThemeSwitch() {
  const [choice, setChoice] = useState<ThemeChoice>(loadTheme);
  return (
    <div className="theme-switch" role="group" aria-label="Colour theme">
      {THEME_OPTIONS.map((o) => (
        <button key={o.key} type="button" aria-pressed={choice === o.key} title={o.help}
          onClick={() => { saveTheme(o.key); setChoice(o.key); }}>{o.label}</button>
      ))}
    </div>
  );
}

/** Persistent header and sidebar around the tabs. */
/** Tabs whose sidebar link does not return to where the tab was left. */
const OPENS_CLEAN = ["/live-testing"];

export function AppShell() {
  // A small dot at the bottom of the menu opens the presenter's reset control; it is not otherwise visible.
  const [adminOpen, setAdminOpen] = useState(false);
  // Each sidebar link brings you back to where its tab was left (BUG-003). The shell re-renders on every navigation,
  // so the links are worked out here from the stored addresses plus the current one; the effect only stores it.
  const location = useLocation();
  const currentTab = TABS.find((t) => location.pathname === t.path)?.path;
  const tabLocations = { ...loadTabLocations(), ...(currentTab ? { [currentTab]: location.search } : {}) };
  // Live Testing always opens clean: reopening an earlier run made it look like a test was running (owner, 2026-12-08).
  // A batch that is still running is shown by the page itself, so a running test never looks stopped.
  for (const path of OPENS_CLEAN) delete tabLocations[path];
  useEffect(() => {
    if (currentTab) saveTabLocations({ ...loadTabLocations(), [currentTab]: location.search });
  }, [currentTab, location.search]);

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
        <ThemeSwitch />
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
        <button type="button" className="admin-dot" aria-label="Presenter controls" title="Presenter controls"
          aria-expanded={adminOpen} onClick={() => setAdminOpen((open) => !open)} />
        {adminOpen ? <DemoReset /> : null}
        </div>
        <main id="main" className="workspace" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
