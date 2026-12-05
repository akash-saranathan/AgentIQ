import { PageHeader } from "./PageHeader";
import { EmptyState, StatusPill } from "../components/shared";
import type { TabDefinition } from "../types/tabs";

/**
 * Shell content for a tab whose real functionality arrives in a later phase.
 * It is explicitly marked as not implemented, so no placeholder reads as working.
 */
export function TabPlaceholder({ tab, index }: { tab: TabDefinition; index: number }) {
  return (
    <>
      <PageHeader
        eyebrow={`Tab ${index + 1}`}
        title={tab.label}
        description={tab.purpose}
        meta={<StatusPill tone="warn">Not implemented yet</StatusPill>}
      />
      <EmptyState title="Screen not built yet">
        <p>This screen is a shell placeholder. It is built in Phase {tab.implementedIn}.</p>
      </EmptyState>
    </>
  );
}
