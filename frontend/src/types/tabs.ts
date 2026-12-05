/** The seven product tabs, in the order fixed by the build prompt (Section 2). */
export interface TabDefinition {
  path: string;
  label: string;
  purpose: string;
  /** Phase that implements the screen's real functionality. */
  implementedIn: number;
}

export const TABS: readonly TabDefinition[] = [
  {
    path: "/banking-agent",
    label: "Banking Agent",
    purpose: "Simulated customer chats with Agent 1 using deterministic tools.",
    implementedIn: 3,
  },
  {
    path: "/trace-evaluation",
    label: "Trace & Evaluation",
    purpose: "Inspect what happened in a conversation and evaluate it.",
    implementedIn: 4,
  },
  {
    path: "/annotation",
    label: "Annotation & Gold",
    purpose: "Human reviewers rate, tag and approve past conversations.",
    implementedIn: 6,
  },
  {
    path: "/test-agent-studio",
    label: "Test Agent Studio",
    purpose: "Define the synthetic customer (Agent 2) used for testing.",
    implementedIn: 8,
  },
  {
    path: "/live-testing",
    label: "Live Testing",
    purpose: "Launch and watch Agent 2 and Agent 1 talk live.",
    implementedIn: 9,
  },
  {
    path: "/pre-production",
    label: "Pre-production",
    purpose: "Assess whether an agent version is ready to release.",
    implementedIn: 10,
  },
  {
    path: "/production-monitoring",
    label: "Production Monitoring",
    purpose: "Detect quality deterioration in simulated production data.",
    implementedIn: 11,
  },
];
