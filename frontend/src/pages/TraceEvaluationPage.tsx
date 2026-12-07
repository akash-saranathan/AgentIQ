import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { eventLabel, fetchTrace, listConversations, type ConversationListItem, type TraceEvent, type TraceView } from "../api/trace";
import { provenance, scenarioName } from "../api/labels";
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

/** A Banking Agent (Tab 1) chat, which that tab can resume; not a test run, seeded case or imported trace. */
const isChat = (c: { environment: string; fixture_label: string | null }) =>
  c.environment === "manual_demo" && !c.fixture_label;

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

/** Tab 2: what happened in a conversation (the trace) and how it scored (the evaluation panel). */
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
        title="Trace & Evaluation"
        description="Every observable step of a conversation: messages, tool attempts and outcomes, guard decisions and state changes."
        meta={<SourceLabel>Conversations: live chats, offline replays and illustrative seeded cases, each tagged</SourceLabel>}
      />
      <div className="trace-layout">
        <section className="agent-setup" aria-labelledby="list-heading">
          <h2 id="list-heading" className="section-title">Conversations</h2>
          {conversations === null && !listError ? <LoadingState label="Loading conversations…" /> : null}
          {listError ? <ErrorState title="Conversations unavailable" detail={listError} retry /> : null}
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
                  <span>{scenarioName(c.scenario_id)}</span>{" "}
                  <span className="muted conversation-list__id">{c.id}</span>{" "}
                  <span className="muted">
                    <StatusPill tone={provenance(c).tone}>{provenance(c).text}</StatusPill>
                    {` · ${c.status} · ${c.event_count} events`}
                  </span>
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
              {trace.conversation ? (
                <p className="muted provenance-line">
                  <StatusPill tone={provenance(trace.conversation).tone}>{provenance(trace.conversation).text}</StatusPill>{" "}
                  {scenarioName(trace.conversation.scenario_id)} · {trace.conversation.status} ·{" "}
                  {provenance(trace.conversation).detail}
                  {trace.conversation.runtime_mode === "live_model" ? ` Model: ${trace.conversation.model_id}.` : ""}
                  {" "}
                  {trace.conversation.status === "completed" ? (
                    <Link to={`/annotation?case=${encodeURIComponent(trace.conversation_id)}`}>Review in Annotation</Link>
                  ) : isChat(trace.conversation) ? (
                    <span>
                      Still active:{" "}
                      <Link to={`/banking-agent?conversation=${encodeURIComponent(trace.conversation_id)}`}>Resume in Banking Agent</Link>
                      {" "}to continue it, or end it there before it can be reviewed.
                    </span>
                  ) : (
                    <span>Still active: end it in Banking Agent before it can be reviewed.</span>
                  )}
                  {trace.conversation.status === "completed" && isChat(trace.conversation) ? (
                    <>
                      {" · "}
                      <Link to={`/banking-agent?conversation=${encodeURIComponent(trace.conversation_id)}`}>Open in Banking Agent</Link>
                    </>
                  ) : null}
                </p>
              ) : null}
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
          {selected && trace ? (
            <EvaluationPanel key={selected} conversationId={selected} />
          ) : selected && !traceError ? (
            <h2 id="eval-heading" className="section-title">Evaluation</h2>
          ) : selected ? (
            <>
              <h2 id="eval-heading" className="section-title">Evaluation</h2>
              <EmptyState title="Nothing to evaluate">
                <p>This conversation could not be found. Choose one from the list.</p>
              </EmptyState>
            </>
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
