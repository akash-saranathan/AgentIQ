import { useState, type ReactNode } from "react";

/** Shows where data comes from. Always visible on data screens (spec: source/mode labels). */
export function SourceLabel({ children }: { children: ReactNode }) {
  return <span className="source-label" data-testid="source-label">{children}</span>;
}

export type Tone = "neutral" | "ok" | "warn" | "risk";

/** Status uses text as well as colour, so it is never colour-only. */
export function StatusPill({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`status-pill status-pill--${tone}`}>{children}</span>;
}

export function MetricTile({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="metric-tile">
      <div className="metric-tile__label">{label}</div>
      <div className="metric-tile__value">{value}</div>
      {hint ? <div className="metric-tile__hint">{hint}</div> : null}
    </div>
  );
}

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
}

export function DataTable<T>({ caption, columns, rows, rowKey }: {
  caption: string;
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
}) {
  return (
    <table className="data-table">
      <caption>{caption}</caption>
      <thead>
        <tr>
          {columns.map((c) => (
            <th scope="col" key={c.key}>{c.header}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={rowKey(row)}>
            {columns.map((c) => (
              <td key={c.key}>{c.render(row)}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export interface TimelineItem {
  id: string;
  title: string;
  detail?: string;
}

export function Timeline({ items, label }: { items: TimelineItem[]; label: string }) {
  return (
    <ol className="timeline" aria-label={label}>
      {items.map((item) => (
        <li key={item.id} className="timeline__item">
          <div className="timeline__title">{item.title}</div>
          {item.detail ? <div className="timeline__detail">{item.detail}</div> : null}
        </li>
      ))}
    </ol>
  );
}

/** `numbered` adds "Agent 1" or "Agent 2" beside the name, for screens where the two agents talk to each other. */
/** The assistant's name wherever it speaks in a chat transcript. */
export const AGENT_NAME = "Chase Agent";

export function ChatBubble({ actor, children, numbered = false, label, time }: {
  actor: "customer" | "agent1" | "agent2"; children: ReactNode; numbered?: boolean;
  /** Name shown above the message. null hides it (chat-style); undefined uses the default name. */
  label?: string | null;
  /** A short time shown under the message, for example "14:05". */
  time?: string | null;
}) {
  const names = { customer: "Customer", agent1: AGENT_NAME, agent2: "Test customer" };
  const number = { customer: null, agent1: "Agent 1", agent2: "Agent 2" }[actor];
  const name = label === undefined ? names[actor] : label;
  return (
    <div className={`chat-bubble chat-bubble--${actor}`}>
      {name !== null || (numbered && number) ? (
        <div className="chat-bubble__actor">
          {numbered && number ? <span className={`agent-tag agent-tag--${actor}`}>{number}</span> : null}
          {name !== null ? <span>{name}</span> : null}
        </div>
      ) : null}
      <div>{children}</div>
      {time ? <div className="chat-bubble__time">{time}</div> : null}
    </div>
  );
}

export function FilterBar({ children, label }: { children: ReactNode; label: string }) {
  return <div role="group" aria-label={label} className="filter-bar">{children}</div>;
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="state state--empty" role="status">
      <h2 className="state__title">{title}</h2>
      {children ? <div>{children}</div> : null}
    </div>
  );
}

/** `retry` adds a "Try again" button that reloads the page: for load failures, such as the API being down. */
export function ErrorState({ title, detail, retry = false }: { title: string; detail?: string; retry?: boolean }) {
  return (
    <div className="state state--error" role="alert">
      <h2 className="state__title">{title}</h2>
      {detail ? <div>{detail}</div> : null}
      {retry ? (
        <p className="state__action">
          <button type="button" className="button button--secondary" onClick={() => window.location.reload()}>Try again</button>
        </p>
      ) : null}
    </div>
  );
}

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return <div className="state state--loading" role="status">{label}</div>;
}

/**
 * A section that opens and closes, for technical detail that most readers can skip (Phase 15). Built on
 * <details>, so it works with the keyboard and screen readers without extra code.
 */
export function Disclosure({ summary, children, open, defaultOpen = false, onToggle, className, id, keepMounted = false }: {
  summary: ReactNode;
  children: ReactNode;
  /** Pass to control it from outside; leave out to let it keep its own state. */
  open?: boolean;
  defaultOpen?: boolean;
  onToggle?: (open: boolean) => void;
  className?: string;
  id?: string;
  /** Keep the content in the page while closed (the browser hides it): for form fields and text that must persist. */
  keepMounted?: boolean;
}) {
  const [own, setOwn] = useState(defaultOpen);
  const isOpen = open ?? own;
  return (
    <details
      id={id}
      className={`disclosure${className ? ` ${className}` : ""}`}
      open={isOpen}
    >
      {/* React owns the open state (the browser's own toggle is cancelled), so it can also be opened from outside. */}
      <summary
        className="disclosure__summary"
        onClick={(e) => {
          e.preventDefault();
          setOwn(!isOpen);
          onToggle?.(!isOpen);
        }}
      >
        {summary}
      </summary>
      {isOpen || keepMounted ? <div className="disclosure__body">{children}</div> : null}
    </details>
  );
}

/**
 * A short explanation that appears on hover or keyboard focus. The text is also the control's accessible
 * description, so it never depends on the pointer.
 */
export function InfoTip({ label, children }: { label: string; children: ReactNode }) {
  return (
    <span className="info-tip">
      <button type="button" className="info-tip__button" aria-label={label}>
        <span aria-hidden="true">?</span>
      </button>
      <span role="tooltip" className="info-tip__text">{children}</span>
    </span>
  );
}

/** A label for how a result was decided: Rules, LLM judge or Hybrid, with what that means on hover or focus. */
export function MethodTag({ method, help }: { method: string; help?: string }) {
  return (
    <span className="method-tag" title={help}>
      {method}
    </span>
  );
}
