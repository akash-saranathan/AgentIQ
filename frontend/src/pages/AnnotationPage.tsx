import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ReviewApiError,
  emptyPayload,
  getReviewCase,
  listReviewCases,
  reopenReview,
  saveReviewDraft,
  seedReview,
  submitReview,
  type CaseDetail,
  type RatingValue,
  type ReviewPayload,
  type ReviewQueueItem,
  type ReviewResult,
} from "../api/review";
import { EmptyState, ErrorState, LoadingState, StatusPill, type Tone } from "../components/shared";
import { PageHeader } from "./PageHeader";

const TECHNICAL = ["factual_accuracy", "hallucination_free", "consistency", "tool_trajectory"];
const SCORED = ["relevance", "tone_professionalism"];
const STATUS_TONE: Record<string, Tone> = { not_started: "neutral", draft: "warn", submitted: "ok" };
const STATUS_TEXT: Record<string, string> = { not_started: "Not started", draft: "Draft", submitted: "Submitted" };

function Queue({ items, counts, selected }: {
  items: ReviewQueueItem[];
  counts: { total: number; not_started: number; draft: number; submitted: number };
  selected: string | null;
}) {
  const [, setParams] = useSearchParams();
  return (
    <section className="agent-setup" aria-labelledby="queue-heading">
      <h2 id="queue-heading" className="section-title">Review queue</h2>
      <p className="muted">
        {counts.submitted} submitted · {counts.draft} draft · {counts.not_started} not started
      </p>
      <ul className="conversation-list">
        {items.map((c) => (
          <li key={c.conversation_id}>
            <button
              type="button"
              className="conversation-list__item"
              aria-current={selected === c.conversation_id ? "true" : undefined}
              onClick={() => setParams({ case: c.conversation_id })}
            >
              <span>{c.title}</span>
              <span className="muted">
                <StatusPill tone={STATUS_TONE[c.review_status]}>{STATUS_TEXT[c.review_status]}</StatusPill>
                {c.fixture_label ? ` · ${c.fixture_label.split(":")[0]}` : ""}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Evidence({ detail }: { detail: CaseDetail }) {
  const toolSteps = detail.events.filter((e) =>
    ["tool_started", "tool_finished", "consent_decision", "policy_guard"].includes(e.event_type));
  return (
    <section className="agent-chat" aria-labelledby="transcript-heading">
      <h2 id="transcript-heading" className="section-title">{detail.title}</h2>
      {detail.ground_truth ? (
        <div className="ground-truth">
          <p><strong>Expected behavior:</strong> {detail.ground_truth.expected_behavior}</p>
          <p><strong>Expected outcome:</strong> {detail.ground_truth.expected_outcome}</p>
          <p><strong>Policy:</strong> {detail.ground_truth.policy}</p>
        </div>
      ) : null}
      <ol className="review-transcript" aria-label="Transcript">
        {detail.messages.map((m) => (
          <li key={m.id} className={`review-message review-message--${m.actor}`}>
            <span className="muted">{m.actor === "customer" ? "Customer" : "Assistant"}</span>
            <p>{m.content}</p>
          </li>
        ))}
      </ol>
      <h3 className="section-title">Tool steps</h3>
      {toolSteps.length === 0 ? <p className="muted">No tool steps in this conversation.</p> : (
        <ul className="review-steps">
          {toolSteps.map((e) => (
            <li key={e.event_id}>
              <code>{e.tool_name ?? e.event_type}</code> · {e.status}
              {e.error_code ? <span> · {e.error_code}</span> : null}
            </li>
          ))}
        </ul>
      )}
      {!detail.integrity.ok ? <p role="alert">The trace has missing events: {detail.integrity.missing_seq.join(", ")}.</p> : null}
    </section>
  );
}

function ReviewForm({ detail, onChanged }: { detail: CaseDetail; onChanged: (d: CaseDetail) => void }) {
  const metricKeys = Object.keys(detail.metric_labels);
  const [payload, setPayload] = useState<ReviewPayload>(() => ({
    ...emptyPayload(metricKeys), ...detail.review.payload,
    ratings: { ...emptyPayload(metricKeys).ratings, ...detail.review.payload.ratings },
  }));
  const [revision, setRevision] = useState(detail.review.revision);
  const [status, setStatus] = useState(detail.review.status);
  const [message, setMessage] = useState<string | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const [conflict, setConflict] = useState(false);
  const [busy, setBusy] = useState(false);
  const locked = status === "submitted";

  const setRating = (key: string, patch: Partial<RatingValue>) =>
    setPayload((p) => ({ ...p, ratings: { ...p.ratings, [key]: { ...p.ratings[key], ...patch } } }));

  const toggleLabel = (label: string) =>
    setPayload((p) => ({
      ...p,
      error_labels: p.error_labels.includes(label)
        ? p.error_labels.filter((l) => l !== label)
        : [...p.error_labels, label],
    }));

  const handleError = (e: unknown, fallback: string) => {
    setConflict(false);
    setProblems([]);
    if (e instanceof ReviewApiError) {
      if (e.code === "REVISION_CONFLICT") setConflict(true);
      setProblems(e.problems);
      setMessage(e.message);
    } else {
      setMessage(fallback);
    }
  };

  const save = async (): Promise<number | null> => {
    setBusy(true);
    try {
      const saved = await saveReviewDraft(detail.conversation_id, revision, payload);
      setRevision(saved.revision);
      setStatus(saved.status);
      setMessage(`Draft saved (revision ${saved.revision}) at ${new Date().toLocaleTimeString()}.`);
      setProblems([]);
      setConflict(false);
      return saved.revision;
    } catch (e) {
      handleError(e, "The draft could not be saved.");
      return null;
    } finally {
      setBusy(false);
    }
  };

  const submit = async () => {
    const saved = await save();
    if (saved === null) return;
    setBusy(true);
    try {
      const done = await submitReview(detail.conversation_id, saved);
      setRevision(done.revision);
      setStatus(done.status);
      setMessage("Review submitted. It is locked until you reopen it.");
      setProblems([]);
      onChanged(await getReviewCase(detail.conversation_id));
    } catch (e) {
      handleError(e, "The review could not be submitted.");
    } finally {
      setBusy(false);
    }
  };

  const reopen = async () => {
    setBusy(true);
    try {
      const reopened = await reopenReview(detail.conversation_id, revision);
      setRevision(reopened.revision);
      setStatus(reopened.status);
      setMessage("Review reopened for editing.");
    } catch (e) {
      handleError(e, "The review could not be reopened.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="review-form" aria-label="Review" onSubmit={(e) => e.preventDefault()}>
      <fieldset disabled={locked || busy}>
        {[["Technical", metricKeys.filter((k) => TECHNICAL.includes(k))],
          ["Business", metricKeys.filter((k) => !TECHNICAL.includes(k))]].map(
          ([group, keys]) => (
            <section key={group as string}>
              <h3 className="section-title">{group as string} metrics</h3>
              {(keys as string[]).map((key) => {
                const rating = payload.ratings[key];
                const needsReason = rating.result === "fail" || rating.result === "na";
                return (
                  <fieldset key={key} className="rating-row">
                    <legend>{detail.metric_labels[key]}</legend>
                    {(["pass", "fail", "na"] as ReviewResult[]).map((r) => (
                      <label key={r} className="rating-option">
                        <input type="radio" name={`rating-${key}`} checked={rating.result === r}
                          onChange={() => setRating(key, { result: r })} />
                        {r === "na" ? "N/A" : r}
                      </label>
                    ))}
                    {SCORED.includes(key) ? (
                      <label className="rating-option">
                        Score
                        <input type="number" min={1} max={5} value={rating.score ?? ""}
                          onChange={(e) => setRating(key, { score: e.target.value ? Number(e.target.value) : null })} />
                      </label>
                    ) : null}
                    {needsReason ? (
                      <label className="field">
                        Reason (required)
                        <textarea value={rating.reason ?? ""} rows={2}
                          onChange={(e) => setRating(key, { reason: e.target.value })} />
                      </label>
                    ) : null}
                  </fieldset>
                );
              })}
            </section>
          ),
        )}

        <fieldset className="rating-row">
          <legend>Error labels</legend>
          {Object.entries(detail.error_labels).map(([label, text]) => (
            <label key={label} className="rating-option">
              <input type="checkbox" checked={payload.error_labels.includes(label)} onChange={() => toggleLabel(label)} />
              {text}
            </label>
          ))}
        </fieldset>

        <label className="field">
          Severity
          <select value={payload.severity ?? ""}
            onChange={(e) => setPayload((p) => ({ ...p, severity: (e.target.value || null) as ReviewPayload["severity"] }))}>
            <option value="">Not set</option>
            <option value="minor">Minor</option>
            <option value="major">Major</option>
            <option value="critical">Critical</option>
          </select>
        </label>
        <label className="field">
          Expected correction
          <textarea rows={2} value={payload.expected_correction ?? ""}
            onChange={(e) => setPayload((p) => ({ ...p, expected_correction: e.target.value }))} />
        </label>
        <label className="field">
          Comment
          <textarea rows={3} value={payload.comment ?? ""}
            onChange={(e) => setPayload((p) => ({ ...p, comment: e.target.value }))} />
        </label>
      </fieldset>

      <div className="review-actions">
        {locked ? (
          <button type="button" className="button" disabled={busy} onClick={reopen}>Reopen to edit</button>
        ) : (
          <>
            <button type="button" className="button" disabled={busy} onClick={save}>Save draft</button>
            <button type="button" className="button" disabled={busy} onClick={submit}>Submit review</button>
          </>
        )}
      </div>
      <p role="status" aria-live="polite">{message}</p>
      {problems.length > 0 ? (
        <ul className="review-problems">
          {problems.map((p) => <li key={p}>{p}</li>)}
        </ul>
      ) : null}
      {conflict ? (
        <button type="button" className="button" onClick={async () => onChanged(await getReviewCase(detail.conversation_id))}>
          Reload the latest version
        </button>
      ) : null}
      <p className="muted">Status: {STATUS_TEXT[status]} · revision {revision}</p>
    </form>
  );
}

function AutomatedReveal({ detail, onReveal }: { detail: CaseDetail; onReveal: () => void }) {
  if (!detail.automated) {
    return <button type="button" className="button" onClick={onReveal}>Show automated result</button>;
  }
  return (
    <div className="automated-reveal">
      <p>
        Automated verdict: <strong>{detail.automated.verdict}</strong> · judge: {detail.automated.judge_mode}
        {detail.automated.critical_failure ? " · critical failure" : ""}
      </p>
      <ul>
        {detail.automated.metrics.map((m) => (
          <li key={m.metric_key}>{detail.metric_labels[m.metric_key]}: {m.status}</li>
        ))}
      </ul>
    </div>
  );
}

/** Human review. Reviewers rate from the transcript and trace; automated results stay hidden until requested. */
export function AnnotationPage() {
  const [params] = useSearchParams();
  const selected = params.get("case");
  const [queue, setQueue] = useState<Awaited<ReturnType<typeof listReviewCases>> | null>(null);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reveal, setReveal] = useState(false);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        await seedReview();
        const loaded = await listReviewCases();
        if (active) setQueue(loaded);
      } catch {
        if (active) setError("Could not load the review queue. Check that the API is running.");
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selected) return;
    let active = true;
    getReviewCase(selected, reveal)
      .then((d) => { if (active) setDetail(d); })
      .catch(() => { if (active) setError("This case could not be loaded."); });
    return () => { active = false; };
  }, [selected, reveal]);

  const refresh = async (d: CaseDetail) => {
    setDetail(d);
    setQueue(await listReviewCases());
  };

  return (
    <>
      <PageHeader title="Annotation & Gold" description="Rate completed conversations independently of the automated evaluation." />
      {error ? <ErrorState title="Review unavailable" detail={error} /> : null}
      {!queue && !error ? <LoadingState label="Loading review queue…" /> : null}
      {queue ? (
        <div className="review-layout">
          <Queue items={queue.cases} counts={queue.counts} selected={selected} />
          {!selected ? (
            <EmptyState title="Select a case">
              <p>Choose a case to read its transcript and rate it.</p>
            </EmptyState>
          ) : detail ? (
            <>
              <Evidence detail={detail} />
              <aside className="agent-side" aria-label="Rating">
                <AutomatedReveal detail={detail} onReveal={() => setReveal(true)} />
                <ReviewForm key={`${detail.conversation_id}-${detail.review.revision}`} detail={detail} onChanged={refresh} />
              </aside>
            </>
          ) : <LoadingState label="Loading case…" />}
        </div>
      ) : null}
    </>
  );
}
