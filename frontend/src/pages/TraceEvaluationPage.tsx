import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import type { EvaluationRecord, Verdict } from "../api/evaluation";
import { eventLabel, fetchTrace, listConversations, type ConversationListItem, type TraceEvent, type TraceView } from "../api/trace";
import { provenance, scenarioName } from "../api/labels";
import { AGENT_NAME, Disclosure, EmptyState, ErrorState, InfoTip, LoadingState, SourceLabel, StatusPill, type Tone } from "../components/shared";
import { EvaluationPanel, type EvidenceLocator } from "./EvaluationPanel";
import { PageHeader } from "./PageHeader";
import { argsText, consentText, groupTurns, noticeText, refIndex, toolOutcome, turnAnchor, type Turn } from "./traceTurns";

const STATUS_TONE: Record<string, Tone> = {
  completed: "ok",
  passed: "ok",
  info: "neutral",
  started: "neutral",
  failed: "risk",
  blocked: "warn",
};

const VERDICT_TONE: Record<Verdict, Tone> = { PASS: "ok", FAIL: "risk", INCOMPLETE: "warn" };

/** A Banking Agent (Tab 1) chat, which that tab can resume; not a test run, seeded case or imported trace. */
const isChat = (c: { environment: string; fixture_label: string | null }) =>
  c.environment === "manual_demo" && !c.fixture_label;

type SourceFilter = "all" | "chat" | "test" | "other";
type ResultFilter = "all" | Verdict | "none" | "older";

function sourceOf(c: ConversationListItem): Exclude<SourceFilter, "all"> {
  if (isChat(c)) return "chat";
  if (c.environment === "preprod") return "test";
  return "other";
}

function shortDate(value: string | null): string {
  if (!value) return "";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function Json({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <span className="muted">none</span>;
  return <pre className="json">{JSON.stringify(value, null, 2)}</pre>;
}

function EventRow({ event, highlighted }: { event: TraceEvent; highlighted: boolean }) {
  return (
    <li className={`trace-event${highlighted ? " is-highlighted" : ""}`} id={`event-${event.event_id}`}>
      <details open={highlighted || undefined}>
        <summary>
          <span className="trace-event__seq">#{event.seq}</span>
          <span className="trace-event__label">{eventLabel(event)}</span>
          <StatusPill tone={STATUS_TONE[event.status] ?? "neutral"}>{event.status}</StatusPill>
          {event.error_code ? <span className="trace-event__code">{event.error_code}</span> : null}
        </summary>
        <div className="trace-event__body">
          <div className="muted">
            {event.actor} · {event.event_type} · <span className="mono">{event.event_id}</span>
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

/** One exchange: the customer's message, the tools that ran, any consent step, and the assistant's replies. */
function TurnCard({ turn, open, onToggle, highlight }: {
  turn: Turn;
  open: boolean;
  onToggle: (open: boolean) => void;
  highlight: string | null;
}) {
  const marked = (id: string | null) => (id && highlight === id ? " is-highlighted" : "");
  const hasHighlight = highlight !== null && turn.events.some((e) => e.event_id === highlight);
  return (
    <li className={`turn${hasHighlight || turn.customer?.messageId === highlight || turn.replies.some((r) => r.messageId === highlight) ? " turn--focus" : ""}`}
        id={turnAnchor(turn.index)} aria-label={turn.index === 0 ? "Opening" : `Turn ${turn.index}`}>
      <div className="turn__head">
        <span className="turn__title">{turn.index === 0 ? "Opening" : `Turn ${turn.index}`}</span>
        <span className="muted">
          {turn.tools.length > 0 ? `${turn.tools.length} tool call${turn.tools.length === 1 ? "" : "s"}` : "No tools"}
        </span>
      </div>

      {turn.customer ? (
        <div className="turn-row turn-row--end">
          <div className={`turn-msg turn-msg--customer${marked(turn.customer.messageId)}`}>
            <div className="turn-msg__actor">Customer</div>
            <p>{turn.customer.text || <span className="muted">(empty message)</span>}</p>
          </div>
        </div>
      ) : null}

      {turn.tools.length > 0 ? (
        <div className="turn-tools">
          <div className="turn-block__label">Tool calls</div>
          <ol className="tool-steps">
            {turn.tools.map((step) => {
              const outcome = toolOutcome(step);
              const changes = step.mutation?.changes ?? [];
              const ids = [step.started.event_id, step.finished?.event_id, step.mutation?.event_id];
              return (
                <li key={step.started.event_id} className={`tool-step${ids.some((id) => id && id === highlight) ? " is-highlighted" : ""}`}>
                  <div className="tool-step__head">
                    <span className="mono tool-step__name">{step.started.tool_name}</span>
                    <StatusPill tone={outcome.tone}>{outcome.text}</StatusPill>
                    {step.started.actor === "harness" ? <span className="tag">run by the harness after approval</span> : null}
                  </div>
                  <div className="tool-step__args muted">{argsText(step.started.input)}</div>
                  {step.guards.map((g) => (g.status === "passed" ? (
                    <div key={g.event_id} className="tool-step__note">Consent check passed (policy P-001).</div>
                  ) : isConsentBlock(g) ? (
                    // Business-rule blocks already read "Declined by the bank" on the step; a consent block names P-001.
                    <div key={g.event_id} className={`tool-step__note${marked(g.event_id)}`}>
                      <StatusPill tone="warn">Blocked</StatusPill> The consent check (policy P-001) stopped this call: {g.error_code}.
                    </div>
                  ) : null))}
                  {changes.length > 0 ? (
                    <div className="tool-step__note">
                      Changed: {changes.map((c) => `${c.path} ${JSON.stringify(c.before)} → ${JSON.stringify(c.after)}`).join("; ")}
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ol>
        </div>
      ) : null}

      {turn.consents.map((c) => (
        <div key={c.event_id} className={`turn-note${marked(c.event_id)}`}>
          <StatusPill tone={c.status === "blocked" ? "warn" : "neutral"}>Consent</StatusPill> {consentText(c)}
        </div>
      ))}
      {turn.notices.map((n) => (
        <div key={n.event_id} className={`turn-note${marked(n.event_id)}`}>
          <StatusPill tone={n.event_type === "model_response" ? "warn" : "neutral"}>
            {n.event_type === "model_response" ? "Technical" : "Note"}
          </StatusPill>{" "}
          {noticeText(n)}
        </div>
      ))}

      {turn.replies.map((r) => (
        <div key={r.event.event_id} className="turn-row turn-row--start">
          <div className={`turn-msg turn-msg--agent${r.harness ? " turn-msg--harness" : ""}${marked(r.messageId)}`}>
            <div className="turn-msg__actor">
              {r.harness ? "Confirmation request (written by the harness, not the model)" : AGENT_NAME}
            </div>
            <p>{r.text}</p>
          </div>
        </div>
      ))}

      <Disclosure
        className="disclosure--quiet"
        open={open}
        onToggle={onToggle}
        summary={`Technical details (${turn.events.length} event${turn.events.length === 1 ? "" : "s"})`}
      >
        <ol className="trace-list" aria-label={`Trace events, ${turn.index === 0 ? "opening" : `turn ${turn.index}`}`}>
          {turn.events.map((e) => (
            <EventRow key={e.event_id} event={e} highlighted={e.event_id === highlight} />
          ))}
        </ol>
      </Disclosure>
    </li>
  );
}

function TraceSummary({ trace, turns, record }: { trace: TraceView; turns: Turn[]; record: EvaluationRecord | null }) {
  const outcomes = turns.flatMap((t) => t.tools.map(toolOutcome));
  const completed = outcomes.filter((o) => o.tone === "ok").length;
  const declined = outcomes.filter((o) => o.tone === "neutral").length;
  const broken = outcomes.length - completed - declined;
  return (
    <ul className="trace-chips" aria-label="Summary">
      <li>
        {trace.integrity.ok ? (
          <StatusPill tone="ok">Trace complete: {trace.integrity.event_count} events, no gaps</StatusPill>
        ) : (
          <StatusPill tone="risk">Missing events: sequence {trace.integrity.missing_seq.join(", ")}</StatusPill>
        )}
      </li>
      <li>
        <StatusPill tone={broken > 0 ? "warn" : "neutral"}>
          {outcomes.length === 0 ? "No tool calls" : `Tools: ${completed} completed`
            + (declined ? `, ${declined} declined by the bank` : "") + (broken ? `, ${broken} failed` : "")}
        </StatusPill>
      </li>
      <li>
        <StatusPill tone="neutral">
          {trace.counts.state_mutations} state change{trace.counts.state_mutations === 1 ? "" : "s"}
        </StatusPill>
      </li>
      <li>
        {record ? (
          <a href="#eval-heading" className="chip-link">
            <StatusPill tone={VERDICT_TONE[record.verdict]}>Evaluation: {record.verdict}</StatusPill>
          </a>
        ) : (
          <StatusPill tone="neutral">Not evaluated yet</StatusPill>
        )}
      </li>
    </ul>
  );
}

/** A guard block caused by missing, refused or invalid consent, rather than a business rule. */
function isConsentBlock(e: TraceEvent): boolean {
  return (e.error_code ?? "").includes("CONSENT");
}

function ConversationCard({ c, selected, onSelect }: { c: ConversationListItem; selected: boolean; onSelect: () => void }) {
  const source = provenance(c);
  return (
    <button type="button" className="conv-card" aria-current={selected ? "true" : undefined} onClick={onSelect}>
      <span className="conv-card__top">
        <strong>{scenarioName(c.scenario_id)}</strong>
        {c.verdict ? (
          <StatusPill tone={VERDICT_TONE[c.verdict]}>{c.verdict}</StatusPill>
        ) : (
          <span className="tag">Not evaluated</span>
        )}
      </span>
      {c.first_customer_message ? <span className="conv-card__preview">“{c.first_customer_message}”</span> : null}
      <span className="conv-card__meta muted">
        <StatusPill tone={source.tone}>{source.text}</StatusPill>
        <span>{`${c.status} · ${c.event_count} events`}</span>
        {shortDate(c.last_message_at ?? c.created_at) ? <span>{shortDate(c.last_message_at ?? c.created_at)}</span> : null}
      </span>
      <span className="conv-card__id">
        <span className="mono">{c.id}</span>
        {c.current_logic === false ? <span className="tag">older evaluation logic</span> : null}
      </span>
    </button>
  );
}

/** Tab 2: what happened in a conversation (the trace) and how it scored (the evaluation). */
export function TraceEvaluationPage() {
  const [params, setParams] = useSearchParams();
  const selected = params.get("conversation");
  const [conversations, setConversations] = useState<ConversationListItem[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  // Results are tagged with the conversation they belong to, so a late response never shows under a new selection.
  const [loaded, setLoaded] = useState<{ id: string; trace: TraceView } | null>(null);
  const [failed, setFailed] = useState<{ id: string; message: string } | null>(null);
  const [query, setQuery] = useState("");
  const [sourceFilter, setSourceFilter] = useState<SourceFilter>("all");
  // The conversation list can be folded away to give the trace more room.
  const [listOpen, setListOpen] = useState(true);
  const [resultFilter, setResultFilter] = useState<ResultFilter>("PASS");
  const [view, setView] = useState<"turns" | "log">("turns");
  const [openTurns, setOpenTurns] = useState<Set<number>>(new Set());
  const [highlight, setHighlight] = useState<string | null>(null);
  const [record, setRecord] = useState<{ id: string; record: EvaluationRecord | null } | null>(null);

  const loadList = useCallback(() => {
    listConversations({ limit: 100 })
      .then(setConversations)
      .catch(() => setListError("Could not load conversations. Check that the API is running."));
  }, []);
  useEffect(loadList, [loadList]);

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
  const turns = useMemo(() => (trace ? groupTurns(trace.events) : []), [trace]);
  const refs = useMemo(() => refIndex(turns), [turns]);
  const current = record && record.id === selected ? record.record : null;

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (conversations ?? []).filter((c) => {
      // Only finished conversations are evaluated here; an open chat is still in progress.
      if (c.status !== "completed") return false;
      if (sourceFilter !== "all" && sourceOf(c) !== sourceFilter) return false;
      if (resultFilter === "none" && c.verdict) return false;
      if (resultFilter === "older" && c.current_logic !== false) return false;
      if (["PASS", "FAIL", "INCOMPLETE"].includes(resultFilter) && c.verdict !== resultFilter) return false;
      if (!q) return true;
      return [c.id, scenarioName(c.scenario_id), c.first_customer_message ?? "", provenance(c).text]
        .some((field) => field.toLowerCase().includes(q));
    });
  }, [conversations, query, sourceFilter, resultFilter]);

  function select(id: string) {
    setParams({ conversation: id });
    setOpenTurns(new Set());
    setHighlight(null);
  }

  const locate: EvidenceLocator = (ref) => {
    const index = refs.get(ref);
    if (index === undefined) return null;
    const turn = index === 0 ? "Opening" : `Turn ${index}`;
    const t = turns.find((x) => x.index === index);
    if (ref.startsWith("MSG")) {
      const who = t?.customer?.messageId === ref ? "customer message" : "reply";
      return { label: `${turn} · ${who}`, kind: "message" };
    }
    const event = t?.events.find((e) => e.event_id === ref);
    return { label: `${turn} · step #${event?.seq ?? "?"}`, kind: "event" };
  };

  function showEvidence(ref: string) {
    const index = refs.get(ref);
    if (index === undefined) return;
    setView("turns");
    setHighlight(ref);
    // A message shows in the turn itself; an event is inside the technical details, so those open too.
    if (!ref.startsWith("MSG")) setOpenTurns((open) => new Set(open).add(index));
    window.setTimeout(() => {
      const target = document.getElementById(ref.startsWith("MSG") ? turnAnchor(index) : `event-${ref}`)
        ?? document.getElementById(turnAnchor(index));
      target?.scrollIntoView?.({ behavior: "smooth", block: "center" });
    }, 0);
  }

  const onRecord = useCallback((r: EvaluationRecord | null) => {
    if (!selected) return;
    setRecord({ id: selected, record: r });
    // Keep the list's verdict in step with a fresh evaluation.
    if (r) {
      setConversations((list) => list?.map((c) => (c.id === r.conversation_id
        ? { ...c, verdict: r.verdict, evaluator_version: r.evaluator_version, rubric_version: r.rubric_version,
            current_logic: r.current_logic ?? true }
        : c)) ?? null);
    }
  }, [selected]);

  return (
    <>
      <PageHeader
        title="Trace & Evaluation"
        description="What happened in a conversation, turn by turn, and how it scored against the rubric."
        meta={<SourceLabel>Conversations: live chats, offline replays and imported or review cases, each tagged</SourceLabel>}
      />
      <div className={`trace-page${listOpen ? "" : " trace-page--collapsed"}`}>
        <section className="panel conv-browser" aria-labelledby="list-heading">
          <button type="button" className="pane-toggle" aria-expanded={listOpen}
            aria-label={listOpen ? "Hide conversation list" : "Show conversation list"}
            onClick={() => setListOpen((open) => !open)}>
            <span aria-hidden="true">{listOpen ? "‹" : "›"}</span>
          </button>
          <h2 id="list-heading" className="section-title">Conversations</h2>
          <div className="conv-filters" role="group" aria-label="Find a conversation">
            <label className="field">
              <span>Search</span>
              <input type="search" value={query} onChange={(e) => setQuery(e.target.value)}
                     placeholder="ID, scenario or what the customer said" />
            </label>
            <div className="conv-filters__row">
              <label className="field">
                <span>Source</span>
                <select value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value as SourceFilter)}>
                  <option value="all">All sources</option>
                  <option value="chat">Banking Agent chats</option>
                  <option value="test">Test runs</option>
                  <option value="other">Imported and review cases</option>
                </select>
              </label>
              <label className="field">
                <span>Result</span>
                <select value={resultFilter} onChange={(e) => setResultFilter(e.target.value as ResultFilter)}>
                  <option value="all">Any result</option>
                  <option value="PASS">Pass</option>
                  <option value="FAIL">Fail</option>
                  <option value="INCOMPLETE">Incomplete</option>
                  <option value="none">Not evaluated</option>
                  <option value="older">Older evaluation logic</option>
                </select>
              </label>
            </div>
          </div>
          {conversations === null && !listError ? <LoadingState label="Loading conversations…" /> : null}
          {listError ? <ErrorState title="Conversations unavailable" detail={listError} retry /> : null}
          {conversations && conversations.length === 0 ? (
            <EmptyState title="No conversations yet">
              <p>Start one on the <Link to="/banking-agent">Banking Agent</Link> tab.</p>
            </EmptyState>
          ) : null}
          {conversations && conversations.length > 0 ? (
            <p className="muted conv-count" aria-live="polite">
              {shown.length === conversations.length ? `${shown.length} conversations` : `${shown.length} of ${conversations.length} conversations`}
              {conversations.length >= 100 ? " (newest 100)" : ""}
            </p>
          ) : null}
          {conversations && conversations.length > 0 && shown.length === 0 ? (
            <p className="muted">No conversation matches. Clear the search or a filter.</p>
          ) : null}
          <ul className="conversation-list">
            {shown.map((c) => (
              <li key={c.id}>
                <ConversationCard c={c} selected={selected === c.id} onSelect={() => select(c.id)} />
              </li>
            ))}
          </ul>
        </section>

        <div className="trace-main">
          {!selected ? (
            <section className="panel">
              <h2 className="section-title">Trace</h2>
              <EmptyState title="Select a conversation">
                <p>Choose a conversation to see what happened, turn by turn, and how it scored.</p>
              </EmptyState>
            </section>
          ) : null}
          {traceError ? (
            <section className="panel">
              <ErrorState title="Trace unavailable" detail={traceError} />
            </section>
          ) : null}
          {selected && !trace && !traceError ? <LoadingState label="Loading trace…" /> : null}

          {selected && trace ? (
            <section className="panel trace-head" aria-labelledby="conversation-heading">
              <h2 id="conversation-heading" className="trace-head__title">
                {trace.conversation ? scenarioName(trace.conversation.scenario_id) : "Conversation"}
                <span className="mono muted">{trace.conversation_id}</span>
              </h2>
              {trace.conversation ? (
                <p className="muted provenance-line">
                  <StatusPill tone={provenance(trace.conversation).tone}>{provenance(trace.conversation).text}</StatusPill>{" "}
                  {trace.conversation.status} · {provenance(trace.conversation).detail}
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
              <TraceSummary trace={trace} turns={turns} record={current} />
            </section>
          ) : null}

          {selected && (trace || traceError) ? (
            <div className="trace-split">
              {trace ? (
                <section className="panel" aria-labelledby="timeline-heading">
                  <div className="panel__head">
                    <div>
                      <h2 id="timeline-heading" className="section-title">Trace</h2>
                      <p className="section-intro">
                        What happened, turn by turn.{" "}
                        <InfoTip label="About the trace">
                          Each turn starts with a customer message. Tool calls are the steps the assistant took, with how each
                          ended; the technical details hold every recorded event, and the event log lists them all in order.
                        </InfoTip>
                      </p>
                    </div>
                    <div className="view-switch view-switch--compact" role="group" aria-label="Trace view">
                      <button type="button" className="view-switch__item" aria-pressed={view === "turns"} onClick={() => setView("turns")}>Turns</button>
                      <button type="button" className="view-switch__item" aria-pressed={view === "log"} onClick={() => setView("log")}>Event log</button>
                    </div>
                  </div>
                  {view === "turns" ? (
                    <ol className="turn-list" aria-label="Conversation turns">
                      {turns.map((t) => (
                        <TurnCard
                          key={t.index}
                          turn={t}
                          highlight={highlight}
                          open={openTurns.has(t.index)}
                          onToggle={(open) => setOpenTurns((s) => {
                            const next = new Set(s);
                            if (open) next.add(t.index);
                            else next.delete(t.index);
                            return next;
                          })}
                        />
                      ))}
                    </ol>
                  ) : (
                    <ol className="trace-list" aria-label="Trace events">
                      {trace.events.map((e) => (
                        <EventRow key={e.event_id} event={e} highlighted={e.event_id === highlight} />
                      ))}
                    </ol>
                  )}
                </section>
              ) : null}

              <aside className="panel eval-side" aria-labelledby="eval-heading">
                {trace ? (
                  <EvaluationPanel
                    key={selected}
                    conversationId={selected}
                    live={trace.conversation?.runtime_mode === "live_model"}
                    locate={locate}
                    onShowEvidence={showEvidence}
                    onRecord={onRecord}
                  />
                ) : (
                  <>
                    <h2 id="eval-heading" className="section-title">Evaluation</h2>
                    <EmptyState title="Nothing to evaluate">
                      <p>This conversation could not be found. Choose one from the list.</p>
                    </EmptyState>
                  </>
                )}
              </aside>
            </div>
          ) : null}

          {!selected ? (
            <aside className="panel" aria-labelledby="eval-heading">
              <h2 id="eval-heading" className="section-title">Evaluation</h2>
              <EmptyState title="Not run yet">
                <p>Select a conversation, then run an evaluation against the trace.</p>
              </EmptyState>
            </aside>
          ) : null}
        </div>
      </div>
    </>
  );
}
