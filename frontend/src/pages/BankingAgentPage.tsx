import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ApiError,
  createConversation,
  fetchScenarios,
  getConversation,
  sendMessage,
  type ConversationView,
  type ScenarioSummary,
  type SendResult,
} from "../api/conversations";
import { ChatBubble, EmptyState, ErrorState, LoadingState, SourceLabel, StatusPill, Timeline } from "../components/shared";
import { Link } from "react-router-dom";
import { PageHeader } from "./PageHeader";

type Notice = { kind: "error"; title: string; detail?: string } | null;

/** Tab 1: a simulated customer chats with Agent 1. Every reply comes from the live model via the API. */
export function BankingAgentPage() {
  const [scenarios, setScenarios] = useState<ScenarioSummary[] | null>(null);
  const [scenarioId, setScenarioId] = useState("");
  const [conversation, setConversation] = useState<ConversationView | null>(null);
  const [lastSend, setLastSend] = useState<SendResult | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const transcriptEnd = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    fetchScenarios()
      .then((list) => {
        setScenarios(list);
        setScenarioId(list[0]?.scenario_id ?? "");
      })
      .catch(() => setNotice({ kind: "error", title: "Could not load scenarios", detail: "Check that the API is running." }));
  }, []);

  useEffect(() => {
    transcriptEnd.current?.scrollIntoView?.({ block: "end" });
  }, [conversation?.messages.length]);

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

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = draft.trim();
    if (!conversation || !content || busy) return;
    setBusy(true);
    setNotice(null);
    try {
      const result = await sendMessage(conversation.conversation_id, content);
      setLastSend(result);
      setDraft("");
      // Re-read the transcript so the view matches persisted state, not a local guess.
      setConversation(await getConversation(conversation.conversation_id));
    } catch (error) {
      setNotice(errorFrom(error, "The assistant could not reply"));
    } finally {
      setBusy(false);
    }
  }

  const pending = conversation?.pending_action ?? null;

  return (
    <>
      <PageHeader
        eyebrow="Tab 1"
        title="Banking Agent"
        description="Chat with Agent 1 as a simulated customer. Account facts come from deterministic tools; money moves only after you approve."
        meta={
          <>
            <SourceLabel>{conversation ? `Mode: ${conversation.runtime_mode.replace("_", " ")}` : "Demo · Synthetic data"}</SourceLabel>
          </>
        }
      />

      <div className="agent-layout">
        <section className="agent-setup" aria-labelledby="setup-heading">
          <h2 id="setup-heading" className="section-title">Scenario</h2>
          {scenarios === null ? (
            <LoadingState label="Loading scenarios…" />
          ) : (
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
              <button type="button" className="button" onClick={startConversation} disabled={busy || !scenarioId}>
                {conversation ? "New conversation" : "Start conversation"}
              </button>
              {conversation ? (
                <p className="muted">
                  Conversation <code>{conversation.conversation_id}</code> ·{" "}
                  <Link to={`/trace-evaluation?conversation=${encodeURIComponent(conversation.conversation_id)}`}>View trace</Link>
                </p>
              ) : null}
            </>
          )}
          {notice ? <ErrorState title={notice.title} detail={notice.detail} /> : null}
        </section>

        <section className="agent-chat" aria-labelledby="chat-heading">
          <h2 id="chat-heading" className="section-title">Conversation</h2>
          {!conversation ? (
            <EmptyState title="No conversation yet">
              <p>Choose a scenario and start a conversation. Replies come from the configured live model.</p>
            </EmptyState>
          ) : (
            <div className="transcript" role="log" aria-live="polite" aria-label="Transcript">
              {conversation.messages.map((m) => (
                <ChatBubble key={m.seq} actor={m.actor === "customer" ? "customer" : "agent1"}>
                  {m.content}
                </ChatBubble>
              ))}
              <div ref={transcriptEnd} />
            </div>
          )}

          {conversation ? (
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
                {busy ? "Sending…" : "Send"}
              </button>
            </form>
          ) : null}
        </section>

        <aside className="agent-side" aria-labelledby="activity-heading">
          <h2 id="activity-heading" className="section-title">Agent activity</h2>
          {pending ? (
            <div className="proposal" role="status">
              <StatusPill tone="warn">Awaiting your approval</StatusPill>
              <p>
                {pending.action_type === "payment" ? "Card payment" : "Transfer"} of <strong>{pending.amount}</strong>.
                Expires {new Date(pending.expires_at).toUTCString()}.
              </p>
            </div>
          ) : (
            <p className="muted">No money movement is waiting for approval.</p>
          )}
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
