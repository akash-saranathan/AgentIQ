import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { eventLabel, fetchTrace, listConversations, type ConversationListItem, type TraceEvent, type TraceView } from "../api/trace";
import { EmptyState, ErrorState, LoadingState, MetricTile, SourceLabel, StatusPill, type Tone } from "../components/shared";
import { EvaluationPanel } from "./EvaluationPanel";
import { PageHeader } from "./PageHeader";

const STATUS_TONE: Record<string, Tone> = {
  completed: "ok",
  passed: "ok",
  info: "neutral",
  started: "neutral",
  failed: "risk",
  blocked: "warn",
};

function Json({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <span className="muted">none</span>;
  return <pre className="json">{JSON.stringify(value, null, 2)}</pre>;
}

function EventRow({ event }: { event: TraceEvent }) {
  return (
    <li className="trace-event">
      <details>
        <summary>
          <span className="trace-event__seq">#{event.seq}</span>
          <span className="trace-event__label">{eventLabel(event)}</span>
          <StatusPill tone={STATUS_TONE[event.status] ?? "neutral"}>{event.status}</StatusPill>
          {event.error_code ? <span className="trace-event__code">{event.error_code}</span> : null}
        </summary>
        <div className="trace-event__body">
          <div className="muted">
            {event.actor} · {event.event_type}
            {event.duration_ms !== null ? ` · ${event.duration_ms} ms` : ""}
          </div>
          {event.changes && event.changes.length > 0 ? (
            <table className="data-table">
              <caption>State changes</caption>
              <thead>
                <tr><th scope="col">Value</th><th scope="col">Before</th><th scope="col">After</th></tr>
              </thead>
              <tbody>
                {event.changes.map((c) => (
                  <tr key={c.path}>
                    <td>{c.path}</td>
                    <td>{JSON.stringify(c.before)}</td>
                    <td>{JSON.stringify(c.after)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
          <div className="trace-event__io">
            <div><strong>Input</strong><Json value={event.input} /></div>
            <div><strong>Output</strong><Json value={event.output} /></div>
          </div>
        </div>
      </details>
    </li>
  );
}

/** Tab 2: what happened in a conversation. The evaluation panel arrives in Phase 5. */
export function TraceEvaluationPage() {
  const [params, setParams] = useSearchParams();
  const selected = params.get("conversation");
  const [conversations, setConversations] = useState<ConversationListItem[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  // Results are tagged with the conversation they belong to, so a late response never shows under a new selection.
  const [loaded, setLoaded] = useState<{ id: string; trace: TraceView } | null>(null);
  const [failed, setFailed] = useState<{ id: string; message: string } | null>(null);

  useEffect(() => {
    listConversations()
      .then(setConversations)
      .catch(() => setListError("Could not load conversations. Check that the API is running."));
  }, []);

  useEffect(() => {
    if (!selected) return;
    let active = true;
    fetchTrace(selected)
      .then((t) => {
        if (active) setLoaded({ id: selected, trace: t });
      })
      .catch((e: unknown) => {
        if (active) {
          setFailed({ id: selected, message: e instanceof Error ? e.message : "Could not load the trace." });
        }
      });
    return () => {
      active = false;
    };
  }, [selected]);

  const trace = loaded && loaded.id === selected ? loaded.trace : null;
  const traceError = failed && failed.id === selected ? failed.message : null;

  return (
    <>
      <PageHeader
        eyebrow="Tab 2"
        title="Trace & Evaluation"
        description="Every observable step of a conversation: messages, tool attempts and outcomes, guard decisions and state changes."
        meta={<SourceLabel>Demo · Synthetic data</SourceLabel>}
      />
      <div className="trace-layout">
        <section className="agent-setup" aria-labelledby="list-heading">
          <h2 id="list-heading" className="section-title">Conversations</h2>
          {conversations === null && !listError ? <LoadingState label="Loading conversations…" /> : null}
          {listError ? <ErrorState title="Conversations unavailable" detail={listError} /> : null}
          {conversations && conversations.length === 0 ? (
            <EmptyState title="No conversations yet">
              <p>Start one on the <Link to="/banking-agent">Banking Agent</Link> tab.</p>
            </EmptyState>
          ) : null}
          <ul className="conversation-list">
            {(conversations ?? []).map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  className="conversation-list__item"
                  aria-current={selected === c.id ? "true" : undefined}
                  onClick={() => setParams({ conversation: c.id })}
                >
                  <span>{c.id}</span>
                  <span className="muted">{c.status} · {c.event_count} events</span>
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section className="agent-chat" aria-labelledby="timeline-heading">
          <h2 id="timeline-heading" className="section-title">Timeline</h2>
          {traceError ? <ErrorState title="Trace unavailable" detail={traceError} /> : null}
          {!selected ? (
            <EmptyState title="Select a conversation">
              <p>Choose a conversation to see its timeline.</p>
            </EmptyState>
          ) : null}
          {selected && trace ? (
            <>
              <div className="metric-row">
                <MetricTile label="Tool attempts" value={trace.counts.tool_attempts} />
                <MetricTile label="Tool successes" value={trace.counts.tool_successes} />
                <MetricTile label="Tool failures" value={trace.counts.tool_failures} />
                <MetricTile label="Guard blocks" value={trace.counts.guard_blocks} />
                <MetricTile label="State changes" value={trace.counts.state_mutations} />
              </div>
              <p>
                {trace.integrity.ok ? (
                  <StatusPill tone="ok">Trace complete: {trace.integrity.event_count} events, no gaps</StatusPill>
                ) : (
                  <StatusPill tone="risk">Missing events: sequence {trace.integrity.missing_seq.join(", ")}</StatusPill>
                )}
              </p>
              <ol className="trace-list" aria-label="Trace events">
                {trace.events.map((e) => (
                  <EventRow key={e.event_id} event={e} />
                ))}
              </ol>
            </>
          ) : null}
          {selected && !trace && !traceError ? <LoadingState label="Loading trace…" /> : null}
        </section>

        <aside className="agent-side" aria-labelledby="eval-heading">
          {selected ? (
            <EvaluationPanel key={selected} conversationId={selected} />
          ) : (
            <>
              <h2 id="eval-heading" className="section-title">Evaluation</h2>
              <EmptyState title="Not run yet">
                <p>Select a conversation, then run an evaluation against the trace.</p>
              </EmptyState>
            </>
          )}
        </aside>
      </div>
    </>
  );
}
