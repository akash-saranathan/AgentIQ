import { useEffect, useRef, useState, type FormEvent } from "react";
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
import { Link } from "react-router-dom";
import { fetchHealth, type HealthResponse } from "../api/health";
import { PageHeader } from "./PageHeader";

type Notice = { kind: "error"; title: string; detail?: string; retry?: boolean } | null;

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

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal).then((h) => setModel(h.provider)).catch(() => undefined);
    return () => controller.abort();
  }, []);

  useEffect(() => {
    fetchScenarios()
      .then((list) => {
        setScenarios(list);
        setScenarioId(list[0]?.scenario_id ?? "");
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
    setBusy(true);
    setNotice(null);
    setLastSend(null);
    try {
      setConversation(await createConversation(scenarioId));
    } catch (error) {
      setConversation(null);
      setNotice(errorFrom(error, "The conversation could not start"));
    } finally {
      setBusy(false);
    }
  }

  async function endConversation() {
    if (!conversation || busy) return;
    setBusy(true);
    setNotice(null);
    try {
      setConversation(await completeConversation(conversation.conversation_id));
    } catch (error) {
      setNotice(errorFrom(error, "The conversation could not be ended"));
    } finally {
      setBusy(false);
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = draft.trim();
    if (!conversation || !content || busy) return;
    setBusy(true);
    setNotice(null);
    // The message shows at once, with a "replying" status, while the assistant works (D-114: no token streaming).
    setSending(content);
    setDraft("");
    try {
      const result = await sendMessage(conversation.conversation_id, content);
      setLastSend(result);
      // Re-read the transcript so the view matches persisted state, not a local guess.
      setConversation(await getConversation(conversation.conversation_id));
    } catch (error) {
      setDraft(content); // give the text back so it can be sent again
      setNotice(errorFrom(error, "The assistant could not reply"));
    } finally {
      setSending(null);
      setBusy(false);
    }
  }

  const pending = conversation?.pending_action ?? null;

  return (
    <>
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

      <div className="agent-layout">
        <section className="agent-setup" aria-labelledby="setup-heading">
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
                disabled={busy || !scenarioId || model?.configured === false}>
                {conversation ? "New conversation" : "Start conversation"}
              </button>
              {model?.configured === false ? (
                <p className="muted">Chat needs a live model. The other tabs work without one.</p>
              ) : null}
              {conversation ? (
                <p className="muted">
                  Conversation <code>{conversation.conversation_id}</code> ·{" "}
                  <Link to={`/trace-evaluation?conversation=${encodeURIComponent(conversation.conversation_id)}`}>View trace</Link>
                </p>
              ) : null}
            </>
          )}
          {notice ? <ErrorState title={notice.title} detail={notice.detail} retry={notice.retry} /> : null}
        </section>

        <section className="agent-chat" aria-labelledby="chat-heading">
          <h2 id="chat-heading" className="section-title">Conversation</h2>
          {!conversation ? (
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
                <ChatBubble key={m.seq} actor={m.actor === "customer" ? "customer" : "agent1"}>
                  {m.content}
                </ChatBubble>
              ))}
              {sending ? (
                <>
                  <ChatBubble actor="customer">{sending}</ChatBubble>
                  <p className="muted transcript__status" role="status">Assistant is replying…</p>
                </>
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
                  disabled={busy}
                />
              </label>
              <button type="submit" className="button" disabled={busy || !draft.trim()}>
                {sending ? "Sending…" : "Send"}
              </button>
              <button type="button" className="button button--secondary" onClick={endConversation} disabled={busy}>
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
    </>
  );
}
