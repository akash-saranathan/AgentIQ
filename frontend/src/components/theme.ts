/** Light and dark themes. "auto" follows the system setting; a choice is kept in this browser. */
export type ThemeChoice = "auto" | "light" | "dark";

const THEME_KEY = "agentiq.theme";

export const THEME_OPTIONS: { key: ThemeChoice; label: string; help: string }[] = [
  { key: "auto", label: "Auto", help: "Follow the system setting: dark when the computer is in dark mode" },
  { key: "light", label: "Light", help: "Always light" },
  { key: "dark", label: "Dark", help: "Always dark" },
];

export function loadTheme(): ThemeChoice {
  try {
    const stored = localStorage.getItem(THEME_KEY);
    return stored === "light" || stored === "dark" ? stored : "auto";
  } catch {
    return "auto";
  }
}

/** Sets the theme on the whole page. Auto leaves it to the stylesheet's prefers-color-scheme rule. */
export function applyTheme(choice: ThemeChoice): void {
  const root = document.documentElement;
  if (choice === "auto") delete root.dataset.theme;
  else root.dataset.theme = choice;
}

export function saveTheme(choice: ThemeChoice): void {
  try {
    if (choice === "auto") localStorage.removeItem(THEME_KEY);
    else localStorage.setItem(THEME_KEY, choice);
  } catch {
    // Storage can be unavailable (private mode); the choice then lasts until the page is reloaded.
  }
  applyTheme(choice);
}
