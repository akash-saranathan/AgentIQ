import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  ReviewApiError,
  approveReview,
  emptyPayload,
  getReviewCase,
  listReviewCases,
  reopenReview,
  saveReviewDraft,
  seedReview,
  submitReview,
  type CaseDetail,
  type RatingValue,
  type ReviewCounts,
  type ReviewPayload,
  type ReviewQueueItem,
  type ReviewResult,
} from "../api/review";
import { EmptyState, ErrorState, LoadingState, SourceLabel, StatusPill, type Tone } from "../components/shared";
import { GoldDatasetView } from "./GoldDatasetView";
import { PageHeader } from "./PageHeader";
import { provenance } from "../api/labels";
import type { TraceEvent } from "../api/trace";

const TECHNICAL = ["factual_accuracy", "hallucination_free", "consistency", "tool_trajectory"];
const SCORED = ["relevance", "tone_professionalism"];
const STATUS_TONE: Record<string, Tone> = { not_started: "neutral", draft: "warn", submitted: "ok", approved: "ok" };
const STATUS_TEXT: Record<string, string> = {
  not_started: "Not started", draft: "Draft", submitted: "Submitted", approved: "Approved",
};
const SIMPLIFIED_NOTE = "Simplified workflow: as the demo reviewer you approve your own submitted review. " +
  "Approval freezes it, with its evidence, as an immutable gold record.";

function Queue({ items, counts, selected }: {
  items: ReviewQueueItem[];
  counts: ReviewCounts;
  selected: string | null;
}) {
  const [, setParams] = useSearchParams();
  return (
    <section className="agent-setup" aria-labelledby="queue-heading">
      <h2 id="queue-heading" className="section-title">Review queue</h2>
      <p className="muted">
        {counts.approved} approved · {counts.submitted} submitted · {counts.draft} draft · {counts.not_started} not started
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
                {c.gold_versions ? ` · gold v${c.gold_versions}` : ""}
                {" "}<StatusPill tone={provenance(c).tone}>{provenance(c).text}</StatusPill>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

export interface ToolStep { id: string; name: string; plain: boolean; status: string; error: string | null }

const DECISIONS: Record<string, string> = { approve: "approved", reject: "declined", unclear: "unclear reply, asked again",
  superseded: "earlier request replaced" };

/** One line per tool call (its start and finish joined by parent ID), plus the customer's approval and the P-001
 * check named in words. The trace keeps every event; this is the reviewer's summary of it. */
export function toolSteps(events: TraceEvent[]): ToolStep[] {
  const steps: ToolStep[] = [];
  const started = new Map<string, ToolStep>();
  for (const e of events) {
    if (e.event_type === "tool_started") {
      const step = { id: e.event_id, name: e.tool_name ?? "tool", plain: false, status: "started, no result recorded", error: null };
      steps.push(step);
      started.set(e.event_id, step);
    } else if (e.event_type === "tool_finished") {
      const step = e.parent_id ? started.get(e.parent_id) : undefined;
      if (step) Object.assign(step, { status: e.status, error: e.error_code });
      else steps.push({ id: e.event_id, name: e.tool_name ?? "tool", plain: false, status: e.status, error: e.error_code });
    } else if (e.event_type === "consent_decision") {
      const decision = (e.output as { decision?: string } | null)?.decision ?? "";
      steps.push({ id: e.event_id, name: "Customer approval", plain: true,
        status: e.status === "blocked" ? "not accepted" : DECISIONS[decision] ?? e.status, error: e.error_code });
    } else if (e.event_type === "policy_guard") {
      steps.push({ id: e.event_id, name: `P-001 consent check before ${e.tool_name ?? "the action"}`, plain: true,
        status: e.status, error: e.error_code });
    }
  }
  return steps;
}

function Evidence({ detail }: { detail: CaseDetail }) {
  const steps = toolSteps(detail.events);
  return (
    <section className="agent-chat" aria-labelledby="transcript-heading">
      <h2 id="transcript-heading" className="section-title">{detail.title}</h2>
      <p className="muted provenance-line">
        <StatusPill tone={provenance(detail).tone}>{provenance(detail).text}</StatusPill>{" "}
        {provenance(detail).detail}
      </p>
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
      {steps.length === 0 ? <p className="muted">No tool steps in this conversation.</p> : (
        <ul className="review-steps">
          {steps.map((s) => (
            <li key={s.id}>
              {s.plain ? s.name : <code>{s.name}</code>} · {s.status}
              {s.error ? <span> · {s.error}</span> : null}
            </li>
          ))}
        </ul>
      )}
      {!detail.integrity.ok ? <p role="alert">The trace has missing events: {detail.integrity.missing_seq.join(", ")}.</p> : null}
    </section>
  );
}

function ReviewForm({ detail, notice, onChanged }: {
  detail: CaseDetail;
  /** Message from the action that reloaded this case; the form remounts on reload, so the page keeps it. */
  notice: string | null;
  onChanged: (d: CaseDetail, notice?: string) => void;
}) {
  const metricKeys = Object.keys(detail.metric_labels);
  const [payload, setPayload] = useState<ReviewPayload>(() => ({
    ...emptyPayload(metricKeys), ...detail.review.payload,
    ratings: { ...emptyPayload(metricKeys).ratings, ...detail.review.payload.ratings },
  }));
  const [revision, setRevision] = useState(detail.review.revision);
  const [status, setStatus] = useState(detail.review.status);
  const [message, setMessage] = useState<string | null>(notice);
  const [problems, setProblems] = useState<string[]>([]);
  const [conflict, setConflict] = useState(false);
  const [busy, setBusy] = useState(false);
  const locked = status === "submitted" || status === "approved";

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
      const note = "Review submitted. It is locked until you reopen it.";
      setMessage(note);
      setProblems([]);
      onChanged(await getReviewCase(detail.conversation_id), note);
    } catch (e) {
      handleError(e, "The review could not be submitted.");
    } finally {
      setBusy(false);
    }
  };

  const approve = async () => {
    setBusy(true);
    try {
      const done = await approveReview(detail.conversation_id, revision);
      setStatus(done.review.status);
      const note = done.created
        ? `Approved as gold record ${done.gold.gold_id} (version ${done.gold.version}).`
        : `Already approved as gold record ${done.gold.gold_id} (version ${done.gold.version}).`;
      setMessage(note);
      setProblems([]);
      setConflict(false);
      onChanged(await getReviewCase(detail.conversation_id), note);
    } catch (e) {
      handleError(e, "The review could not be approved.");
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
      setMessage(status === "approved"
        ? "Review reopened. Its gold record stays; approving again adds a new version."
        : "Review reopened for editing.");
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
                    <span className="rating-choices">
                      {(["pass", "fail", "na"] as ReviewResult[]).map((r) => (
                        <label key={r} className={`rating-option rating-option--${r}`}>
                          <input type="radio" name={`rating-${key}`} checked={rating.result === r}
                            onChange={() => setRating(key, { result: r })} />
                          {r === "na" ? "N/A" : r === "pass" ? "Pass" : "Fail"}
                        </label>
                      ))}
                    </span>
                    {SCORED.includes(key) ? (
                      <label className="rating-score">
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

        <fieldset className="label-row">
          <legend>Error labels</legend>
          {Object.entries(detail.error_labels).map(([label, text]) => (
            <label key={label} className="label-option">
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
        {status === "submitted" ? (
          <button type="button" className="button" disabled={busy} onClick={approve}>Approve as gold</button>
        ) : null}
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
      {status === "submitted" ? <p className="muted">{SIMPLIFIED_NOTE}</p> : null}
      {detail.gold ? (
        <p className="gold-note">
          Gold record {detail.gold.gold_id} · version {detail.gold.version}
          {detail.gold.versions > 1 ? ` of ${detail.gold.versions}` : ""} · human verdict {detail.gold.human_verdict}
          {" · "}
          <Link to={`/annotation?view=gold&gold=${encodeURIComponent(detail.gold.gold_id)}`}>View gold record</Link>
        </p>
      ) : null}
      <p className="muted">Review status: {STATUS_TEXT[status]} · revision {revision}</p>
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
  const [params, setParams] = useSearchParams();
  const selected = params.get("case");
  const view = params.get("view") === "gold" ? "gold" : "review";
  const [queue, setQueue] = useState<Awaited<ReturnType<typeof listReviewCases>> | null>(null);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  // A failed case load is tied to the case it was for, so choosing another case clears it.
  const [caseFailed, setCaseFailed] = useState<{ id: string; message: string } | null>(null);
  const [reveal, setReveal] = useState(false);
  const [notice, setNotice] = useState<{ caseId: string; text: string } | null>(null);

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
      .catch((e: unknown) => {
        if (active) setCaseFailed({ id: selected, message: e instanceof Error ? e.message : "This case could not be loaded." });
      });
    return () => { active = false; };
  }, [selected, reveal]);

  const refresh = async (d: CaseDetail, text?: string) => {
    setNotice(text ? { caseId: d.conversation_id, text } : null);
    setDetail(d);
    setQueue(await listReviewCases());
  };

  return (
    <>
      <PageHeader title="Annotation & Gold" description="Rate completed conversations independently of the automated evaluation."
        meta={<SourceLabel>Cases: illustrative seeded examples plus your completed runs, each tagged with its source</SourceLabel>} />
      <nav className="view-switch" aria-label="Annotation views">
        <button type="button" className="view-switch__item" aria-current={view === "review" ? "page" : undefined}
          onClick={() => setParams({})}>
          Review queue{queue ? ` (${queue.counts.total})` : ""}
        </button>
        <button type="button" className="view-switch__item" aria-current={view === "gold" ? "page" : undefined}
          onClick={() => setParams({ view: "gold" })}>
          Gold dataset{queue ? ` (${queue.counts.approved} approved)` : ""}
        </button>
      </nav>
      {view === "gold" ? <GoldDatasetView /> : null}
      {view === "review" && error ? <ErrorState title="Review unavailable" detail={error} retry /> : null}
      {view === "review" && !queue && !error ? <LoadingState label="Loading review queue…" /> : null}
      {view === "review" && queue ? (
        <div className="review-layout">
          <Queue items={queue.cases} counts={queue.counts} selected={selected} />
          {!selected ? (
            <EmptyState title="Select a case">
              <p>Choose a case to read its transcript and rate it.</p>
            </EmptyState>
          ) : caseFailed?.id === selected ? (
            <ErrorState title="Case unavailable" detail={`${caseFailed.message} Choose a case from the queue.`} />
          ) : detail && detail.conversation_id === selected ? (
            <>
              <Evidence detail={detail} />
              <aside className="agent-side" aria-label="Rating">
                <AutomatedReveal detail={detail} onReveal={() => setReveal(true)} />
                <ReviewForm key={`${detail.conversation_id}-${detail.review.revision}-${detail.review.status}`} detail={detail}
                  notice={notice?.caseId === detail.conversation_id ? notice.text : null} onChanged={refresh} />
              </aside>
            </>
          ) : <LoadingState label="Loading case…" />}
        </div>
      ) : null}
    </>
  );
}
