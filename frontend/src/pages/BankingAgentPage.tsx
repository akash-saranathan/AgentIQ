import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  ApiError,
  createConversation,
  fetchScenarios,
  completeConversation,
  getConversation,
  sendMessage,
  type ConversationView,
  type ScenarioSummary,
  type SendResult,
} from "../api/conversations";
import { ChatBubble, EmptyState, ErrorState, LoadingState, SourceLabel, StatusPill, Timeline } from "../components/shared";
import { FormattedText, RevealText, TypingDots } from "../components/Reply";
import { Link, useSearchParams } from "react-router-dom";
import { fetchHealth, type HealthResponse } from "../api/health";
import { listConversations, type ConversationListItem } from "../api/trace";
import { scenarioName } from "../api/labels";
import { PageHeader } from "./PageHeader";

type Notice = { kind: "error"; title: string; detail?: string; retry?: boolean } | null;

// BUG-002: the open conversation survives tab changes and reloads. Its ID is kept in the URL and in this browser's
// storage, and the conversation itself is always read again from the backend (never re-sent or re-created).
const STORAGE_KEY = "agentiq.bankingAgent.conversationId";
const HISTORY_LIMIT = 20;
// A conversation that ends with a customer message is still being answered (the reply was in flight when the page
// was left). It is polled instead of letting the customer send again; a turn takes at most about 90 s.
const REPLY_POLL_MS = 2500;
const REPLY_WAIT_MS = 100_000;

function readStoredId(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStoredId(id: string | null) {
  try {
    if (id) window.localStorage.setItem(STORAGE_KEY, id);
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Storage can be blocked; the URL still carries the conversation.
  }
}

function when(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

const lastActor = (view: ConversationView) => view.messages[view.messages.length - 1]?.actor;

/** Tab 1: a simulated customer chats with Agent 1. Every reply comes from the live model via the API. */
export function BankingAgentPage() {
  const [scenarios, setScenarios] = useState<ScenarioSummary[] | null>(null);
  const [scenarioId, setScenarioId] = useState("");
  const [conversation, setConversation] = useState<ConversationView | null>(null);
  const [lastSend, setLastSend] = useState<SendResult | null>(null);
  const [sending, setSending] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const transcriptRef = useRef<HTMLDivElement | null>(null);
  // Which model answers, read once from /api/health: null while unknown, so nothing is claimed before it is known.
  const [model, setModel] = useState<HealthResponse["provider"] | null>(null);
  const [params, setParams] = useSearchParams();
  const urlId = params.get("conversation");
  const [history, setHistory] = useState<ConversationListItem[] | null>(null);
  const [historyFailed, setHistoryFailed] = useState(false);
  const [restoring, setRestoring] = useState(false);
  // The conversation whose in-flight reply was waited for until REPLY_WAIT_MS ran out; the composer opens again.
  const [gaveUpWaiting, setGaveUpWaiting] = useState<string | null>(null);
  // The assistant message that arrived with the latest send: shown word by word. Older messages appear at once.
  const [revealSeq, setRevealSeq] = useState<number | null>(null);
  // The scenario and history panel can be folded away to give the chat more room.
  const [setupOpen, setSetupOpen] = useState(true);
  // The conversation shown now, and a counter so a late response for an earlier choice is ignored.
  const shownId = useRef<string | null>(null);
  const loadToken = useRef(0);

  const refreshHistory = useCallback(() => {
    listConversations({ source: "chat", limit: HISTORY_LIMIT })
      .then((list) => {
        setHistory(list);
        setHistoryFailed(false);
      })
      .catch(() => setHistoryFailed(true));
  }, []);

  const remember = useCallback((id: string | null) => {
    shownId.current = id;
    writeStoredId(id);
    setParams(id ? { conversation: id } : {}, { replace: true });
  }, [setParams]);

  /** Shows a stored conversation exactly as the backend has it: messages, scenario, status and pending approval. */
  const openConversation = useCallback(async (id: string, fromLink: boolean) => {
    const token = ++loadToken.current;
    shownId.current = id;
    setRestoring(true);
    setNotice(null);
    setLastSend(null);
    try {
      const view = await getConversation(id);
      if (token !== loadToken.current) return;
      setConversation(view);
      setScenarioId(view.scenario_id); // the picker shows the open conversation's scenario
      remember(id);
    } catch (error) {
      if (token !== loadToken.current) return;
      setConversation(null);
      remember(null);
      // A remembered conversation can disappear (Reset demo data); only a link someone followed deserves a message.
      if (fromLink || !(error instanceof ApiError && error.status === 404)) {
        setNotice(error instanceof ApiError && error.status === 404
          ? { kind: "error", title: "Conversation not found", detail: "It may have been deleted by Reset demo data. Start a new conversation." }
          : { kind: "error", title: "The conversation could not be loaded", detail: error instanceof ApiError ? error.message : "Something went wrong. Please try again." });
      }
    } finally {
      if (token === loadToken.current) setRestoring(false);
    }
  }, [remember]);

  useEffect(() => {
    refreshHistory();
  }, [refreshHistory]);

  // On arrival, after a reload, or when a link names a conversation: show the one from the URL, else the remembered one.
  useEffect(() => {
    const id = urlId ?? readStoredId();
    if (!id || id === shownId.current) return;
    void openConversation(id, urlId !== null);
  }, [urlId, openConversation]);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal).then((h) => setModel(h.provider)).catch(() => undefined);
    return () => controller.abort();
  }, []);

  useEffect(() => {
    fetchScenarios()
      .then((list) => {
        setScenarios(list);
        // A restored conversation may already have chosen its scenario; keep it.
        setScenarioId((current) => current || (list[0]?.scenario_id ?? ""));
      })
      .catch(() => {
        setScenarios([]);
        setNotice({ kind: "error", title: "Could not load scenarios", detail: "Check that the API is running.", retry: true });
      });
  }, []);

  // Keep the newest message in view by scrolling the transcript box only; the page itself never jumps.
  useEffect(() => {
    const box = transcriptRef.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [conversation?.messages.length, sending]);

  const errorFrom = (error: unknown, fallbackTitle: string): Notice => {
    if (error instanceof ApiError) return { kind: "error", title: fallbackTitle, detail: error.message };
    return { kind: "error", title: fallbackTitle, detail: "Something went wrong. Please try again." };
  };

  async function startConversation() {
    if (!scenarioId) return;
    loadToken.current += 1; // a restore still in flight must not replace the new conversation
    setBusy(true);
    setRestoring(false);
    setNotice(null);
    setLastSend(null);
    try {
      // A new conversation is added; earlier ones stay stored and listed in the history.
      const view = await createConversation(scenarioId);
      setConversation(view);
      remember(view.conversation_id);
      refreshHistory();
    } catch (error) {
      setNotice(errorFrom(error, "The conversation could not start"));
    } finally {
      setBusy(false);
    }
  }

  async function endConversation() {
    if (!conversation || busy || restoring) return;
    setBusy(true);
    setNotice(null);
    try {
      setConversation(await completeConversation(conversation.conversation_id));
      refreshHistory();
    } catch (error) {
      setNotice(errorFrom(error, "The conversation could not be ended"));
    } finally {
      setBusy(false);
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = draft.trim();
    if (!conversation || !content || busy || restoring || awaitingReply) return;
    setBusy(true);
    setNotice(null);
    // The message shows at once, with a "replying" status, while the assistant works (D-114: no token streaming).
    setSending(content);
    setDraft("");
    try {
      const result = await sendMessage(conversation.conversation_id, content);
      setLastSend(result);
      // Re-read the transcript so the view matches persisted state, not a local guess.
      const view = await getConversation(conversation.conversation_id);
      if (shownId.current === view.conversation_id) {
        setConversation(view);
        const latestReply = [...view.messages].reverse().find((m) => m.actor === "agent1");
        setRevealSeq(latestReply?.seq ?? null);
      }
      refreshHistory();
    } catch (error) {
      setDraft(content); // give the text back so it can be sent again
      setNotice(errorFrom(error, "The assistant could not reply"));
    } finally {
      setSending(null);
      setBusy(false);
    }
  }

  // Left while a reply was in flight: the backend is still answering, so wait for it rather than invite a resend.
  const awaitingReply = Boolean(conversation && conversation.status === "active" && !sending
    && lastActor(conversation) === "customer" && gaveUpWaiting !== conversation.conversation_id);

  useEffect(() => {
    if (!awaitingReply || !conversation) return;
    const id = conversation.conversation_id;
    const known = conversation.messages.length;
    const started = Date.now();
    let stopped = false;
    const timer = window.setInterval(() => {
      if (Date.now() - started > REPLY_WAIT_MS) {
        window.clearInterval(timer);
        if (!stopped) setGaveUpWaiting(id);
        return;
      }
      getConversation(id)
        .then((view) => {
          if (!stopped && shownId.current === id && view.messages.length !== known) setConversation(view);
        })
        .catch(() => undefined);
    }, REPLY_POLL_MS);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [awaitingReply, conversation]);

  const pending = conversation?.pending_action ?? null;
  const locked = busy || restoring || awaitingReply;

  return (
    <div className="agent-page">
      <PageHeader
        title="Banking Agent"
        description="Chat with Agent 1 as a simulated customer. Account facts come from deterministic tools; money moves only after you approve."
        meta={
          <>
            {conversation ? <SourceLabel>{`Mode: ${conversation.runtime_mode.replace("_", " ")}`}</SourceLabel>
              : model ? <SourceLabel>{model.configured ? `Live model: ${model.model}` : "Live model: not configured"}</SourceLabel> : null}
          </>
        }
      />

      <div className={`agent-layout${setupOpen ? "" : " agent-layout--collapsed"}`}>
        <section className="agent-setup" aria-labelledby="setup-heading">
          <button type="button" className="pane-toggle" aria-expanded={setupOpen}
            aria-label={setupOpen ? "Hide scenario panel" : "Show scenario panel"}
            onClick={() => setSetupOpen((open) => !open)}>
            <span aria-hidden="true">{setupOpen ? "‹" : "›"}</span>
          </button>
          <h2 id="setup-heading" className="section-title">Scenario</h2>
          {scenarios === null ? (
            <LoadingState label="Loading scenarios…" />
          ) : scenarios.length === 0 ? null : (
            <>
              <label className="field">
                <span>Customer scenario</span>
                <select value={scenarioId} onChange={(e) => setScenarioId(e.target.value)} disabled={busy}>
                  {scenarios.map((s) => (
                    <option key={s.scenario_id} value={s.scenario_id}>
                      {s.flow_label} · {s.variant === "standard" ? "standard" : "low balance"}
                    </option>
                  ))}
                </select>
              </label>
              <button type="button" className="button" onClick={startConversation}
                disabled={locked || !scenarioId || model?.configured === false}>
                {conversation ? "New conversation" : "Start conversation"}
              </button>
              {model?.configured === false ? (
                <p className="muted">Chat needs a live model. The other tabs work without one.</p>
              ) : null}
              {conversation ? (
                <p className="muted">
                  Conversation <code>{conversation.conversation_id}</code> · {scenarioName(conversation.scenario_id)} ·{" "}
                  <Link to={`/trace-evaluation?conversation=${encodeURIComponent(conversation.conversation_id)}`}>View trace</Link>
                </p>
              ) : null}
            </>
          )}
          {notice ? <ErrorState title={notice.title} detail={notice.detail} retry={notice.retry} /> : null}

          <h2 id="history-heading" className="section-title chat-history__title">Conversation history</h2>
          {history === null && !historyFailed ? <LoadingState label="Loading conversations…" /> : null}
          {historyFailed ? <p className="muted">The conversation history could not be loaded.</p> : null}
          {history && history.length === 0 ? <p className="muted">No conversations yet.</p> : null}
          {history && history.length > 0 ? (
            <ul className="conversation-list chat-history" aria-labelledby="history-heading">
              {history.map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    className="conversation-list__item"
                    aria-current={conversation?.conversation_id === c.id ? "true" : undefined}
                    disabled={busy || sending !== null}
                    onClick={() => {
                      if (conversation?.conversation_id !== c.id) void openConversation(c.id, false);
                    }}
                  >
                    <span>{scenarioName(c.scenario_id)}</span>
                    <span className="muted conversation-list__id">{c.id}</span>
                    {c.first_customer_message ? (
                      <span className="chat-history__preview" title={c.first_customer_message}>“{c.first_customer_message}”</span>
                    ) : null}
                    <span className="muted">
                      <StatusPill tone={c.status !== "active" ? "neutral" : c.first_customer_message ? "ok" : "neutral"}>
                        {c.status !== "active" ? "Ended" : c.first_customer_message ? "Active" : "Not started"}
                      </StatusPill>
                      {` · ${when(c.last_message_at ?? c.created_at)} · ${c.message_count} message${c.message_count === 1 ? "" : "s"}`}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </section>

        <section className="agent-chat" aria-labelledby="chat-heading">
          <h2 id="chat-heading" className="section-title">Conversation</h2>
          {!conversation && restoring ? (
            <LoadingState label="Loading the conversation…" />
          ) : !conversation ? (
            model?.configured === false ? (
              <EmptyState title="No live model configured">
                <p>The assistant cannot reply without a model. Add the key to <code>.env</code> as described in the README, then restart the API.</p>
              </EmptyState>
            ) : (
              <EmptyState title="No conversation yet">
                <p>Choose a scenario and start a conversation.{model?.configured ? ` Replies come from the live model (${model.model}).` : ""}</p>
              </EmptyState>
            )
          ) : (
            <div ref={transcriptRef} className="transcript" role="log" aria-live="polite" aria-label="Transcript">
              {conversation.messages.map((m) => (
                m.actor === "customer" ? (
                  <ChatBubble key={m.seq} actor="customer">{m.content}</ChatBubble>
                ) : (
                  <ChatBubble key={m.seq} actor="agent1">
                    {m.seq === revealSeq ? <RevealText text={m.content} /> : <FormattedText text={m.content} />}
                  </ChatBubble>
                )
              ))}
              {sending ? (
                <>
                  <ChatBubble actor="customer">{sending}</ChatBubble>
                  <div className="chat-bubble chat-bubble--agent1 chat-bubble--typing"><TypingDots /></div>
                  <p className="visually-hidden" role="status">Assistant is replying…</p>
                </>
              ) : null}
              {awaitingReply ? (
                <p className="muted transcript__status" role="status">The assistant is still replying to your last message…</p>
              ) : null}
            </div>
          )}

          {conversation && conversation.status !== "active" ? (
            <p className="transcript__ended" role="status">
              Conversation ended. <Link to={`/annotation?case=${encodeURIComponent(conversation.conversation_id)}`}>Review in Annotation</Link>
              {" · "}
              <Link to={`/trace-evaluation?conversation=${encodeURIComponent(conversation.conversation_id)}`}>Evaluate in Trace &amp; Evaluation</Link>
            </p>
          ) : null}
          {conversation && conversation.status === "active" ? (
            <form className="composer" onSubmit={onSubmit}>
              <label className="field field--grow">
                <span className="visually-hidden">Your message</span>
                <input
                  type="text"
                  value={draft}
                  maxLength={1000}
                  placeholder={pending ? "Reply yes to approve or no to cancel" : "Type a message to the assistant"}
                  onChange={(e) => setDraft(e.target.value)}
                  disabled={locked}
                />
              </label>
              <button type="submit" className="button" disabled={locked || !draft.trim()}>
                {sending ? "Sending…" : "Send"}
              </button>
              <button type="button" className="button button--secondary" onClick={endConversation} disabled={locked}>
                End conversation
              </button>
            </form>
          ) : null}
        </section>

        <aside className="agent-side" aria-labelledby="activity-heading">
          <h2 id="activity-heading" className="section-title">Agent activity</h2>
          {pending ? (
            <div className="proposal" role="status">
              <StatusPill tone="warn">Awaiting your approval</StatusPill>
              <dl className="proposal__details">
                <dt>{pending.action_type === "payment" ? "Card payment" : "Transfer"}</dt>
                <dd><strong>{pending.amount}</strong></dd>
                <dt>From</dt>
                <dd>{pending.source}</dd>
                <dt>To</dt>
                <dd>{pending.target}</dd>
                <dt>Expires</dt>
                <dd>{new Date(pending.expires_at).toISOString().slice(11, 16)} UTC</dd>
              </dl>
              <p className="muted">Reply "yes" to approve or "no" to cancel. Nothing moves until you approve.</p>
            </div>
          ) : (
            <p className="muted">No money movement is waiting for approval.</p>
          )}
          {lastSend && lastSend.tool_calls.length === 0 ? (
            <p className="muted">No tool calls in the last reply.</p>
          ) : null}
          {lastSend && lastSend.tool_calls.length > 0 ? (
            <Timeline
              label="Tool calls in the last reply"
              items={lastSend.tool_calls.map((t, i) => ({
                id: `${i}-${t.tool_name}`,
                title: `${t.tool_name} · ${t.status === "ok" ? "succeeded" : "failed"}`,
                detail: t.error_code ? `${t.origin} · ${t.error_code}` : t.origin,
              }))}
            />
          ) : null}
        </aside>
      </div>
    </div>
  );
}
