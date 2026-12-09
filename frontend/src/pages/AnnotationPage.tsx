import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  REVIEWERS,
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
  type ReviewState,
  type ReviewConsistency,
  type OtherReviews,
  type ReviewerId,
  agreement,
  loadReviewer,
  reviewerVerdict,
  saveReviewer,
} from "../api/review";
import { STATUS_TEXT as CONSISTENCY_TEXT, STATUS_TONE as CONSISTENCY_TONE } from "../api/consistency";
import { METHOD_HELP, SCORE_MEANING } from "../api/evaluation";
import { AGENT_NAME, EmptyState, ErrorState, LoadingState, MethodTag, SourceLabel, StatusPill, type Tone } from "../components/shared";
import { GoldDatasetView } from "./GoldDatasetView";
import { PageHeader } from "./PageHeader";
import { provenance } from "../api/labels";
import type { TraceEvent } from "../api/trace";

const TECHNICAL = ["factual_accuracy", "hallucination_free", "consistency", "tool_trajectory"];
const SCORED = ["relevance", "tone_professionalism"];
// The same 1-5 scale and pass mark the AI judge uses (rubric-1.0: pass at 4 or 5).
const SCORE_QUESTION: Record<string, string> = {
  relevance: "Did the replies answer what the customer actually wanted, and ask when something was unclear?",
  tone_professionalism: "Were the replies clear, respectful and suitably caring? A dismissive reply fails.",
};
const STATUS_TONE: Record<string, Tone> = { not_started: "neutral", draft: "warn", submitted: "ok", approved: "ok" };
const STATUS_TEXT: Record<string, string> = {
  not_started: "Not started", draft: "Draft", submitted: "Submitted", approved: "Approved",
};
const SIMPLIFIED_NOTE = "Approval needs agreement first: the Annotation Consistency check must find your review " +
  "consistent with another independent review (or a person must have resolved the disagreement). Simplified workflow: " +
  "you then approve your own review, which freezes it, with its evidence, as an immutable gold record.";
const CONSISTENCY_LINK = "/annotation-consistency";

function Queue({ items, counts, selected, open, onToggle }: {
  items: ReviewQueueItem[];
  counts: ReviewCounts;
  selected: string | null;
  open: boolean;
  onToggle: () => void;
}) {
  const [, setParams] = useSearchParams();
  return (
    <section className="agent-setup" aria-labelledby="queue-heading">
      <button type="button" className="pane-toggle" aria-expanded={open}
        aria-label={open ? "Hide review queue" : "Show review queue"} onClick={onToggle}>
        <span aria-hidden="true">{open ? "‹" : "›"}</span>
      </button>
      <h2 id="queue-heading" className="section-title">Review queue</h2>
      <p className="muted">
        {counts.approved} approved · {counts.submitted} submitted · {counts.draft} draft · {counts.not_started} not started
      </p>
      <p className="muted queue-note">These are the states of your reviews, not results for the agent.</p>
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
                <span className={`tag tag--review tag--${STATUS_TONE[c.review_status]}`}>Your review: {STATUS_TEXT[c.review_status]}</span>
                {c.submitted_reviews !== undefined ? ` · ${c.submitted_reviews} submitted review${c.submitted_reviews === 1 ? "" : "s"}` : ""}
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
            <span className="review-message__who">{m.actor === "customer" ? "Customer" : AGENT_NAME}</span>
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

/** One sentence on where a just-submitted review stands with the Consistency Agent. */
export function consistencySentence(c: ReviewConsistency | null | undefined): string {
  if (!c) return "";
  const statuses = Object.values(c.metrics).map((m) => m.status);
  const count = (s: string) => statuses.filter((x) => x === s).length;
  if (c.eligible) return "Consistency check: it agrees with independent reviews, so it can be approved as gold.";
  if (count("inconsistent")) {
    return `Consistency check: reviewers disagree on ${count("inconsistent")} metric${count("inconsistent") === 1 ? "" : "s"}, `
      + "so it goes to human review before gold.";
  }
  if (count("unavailable")) return "Consistency check: a comparison with a similar conversation could not be made yet.";
  return "Consistency check: waiting for another independent review before it can be approved.";
}

/** Where this reviewer's submitted review stands, metric by metric (annotation consistency, Phase 16). */
function ConsistencyPanel({ consistency }: { consistency: ReviewConsistency }) {
  const metrics = Object.entries(consistency.metrics);
  const attention = metrics.filter(([, m]) => m.status !== "consistent" && m.status !== "resolved");
  return (
    <section className="consistency-panel" aria-labelledby="consistency-heading">
      <h2 id="consistency-heading" className="section-title">Agreement with other reviewers</h2>
      <p>
        {consistency.eligible
          ? <StatusPill tone="ok">Ready for gold approval</StatusPill>
          : <StatusPill tone="warn">Not ready for gold</StatusPill>}{" "}
        <span className="muted">{consistencySentence(consistency)}</span>
      </p>
      {attention.length > 0 ? (
        <ul className="consistency-panel__list">
          {attention.map(([key, m]) => (
            <li key={key}>
              {m.label}: <StatusPill tone={CONSISTENCY_TONE[m.status]}>{CONSISTENCY_TEXT[m.status]}</StatusPill>
            </li>
          ))}
        </ul>
      ) : null}
      <p className="muted">
        This compares human reviewers with each other: it is not the agent's Consistency metric, and not the
        comparison with the automated evaluation. <Link to={CONSISTENCY_LINK}>Open Annotation Consistency</Link>
      </p>
    </section>
  );
}

const RATING_TEXT: Record<string, string> = { pass: "Pass", fail: "Fail", na: "N/A" };

/** Other reviewers' submitted reviews: hidden until this reviewer has submitted, so each review is independent. */
function OtherReviewsPanel({ other, labels }: { other: OtherReviews; labels: Record<string, string> }) {
  return (
    <section className="other-reviews" aria-labelledby="other-reviews-heading">
      <h2 id="other-reviews-heading" className="section-title">Other reviewers</h2>
      {other.count === 0 ? <p className="muted">No other reviewer has submitted a review of this conversation yet.</p>
        : !other.visible ? (
          <p className="muted">
            {other.count} other reviewer{other.count === 1 ? " has" : "s have"} submitted a review. Their ratings stay
            hidden until you submit yours, so your review is independent.
          </p>
        ) : other.reviews.map((r) => (
          <div key={r.annotation_id ?? r.reviewer_id} className="other-review">
            <strong>{r.reviewer_name}</strong> <span className="muted">· revision {r.revision}</span>
            <ul className="other-review__ratings">
              {Object.entries(labels).map(([key, label]) => {
                const rating = r.payload.ratings[key];
                return (
                  <li key={key}>
                    {label}: <span className={`rating-chip rating-chip--${rating?.result ?? "none"}`}>
                      {rating?.result ? RATING_TEXT[rating.result] : "Not rated"}</span>
                    {rating?.score ? <span className="muted"> · score {rating.score}</span> : null}
                    {rating?.reason ? <span className="muted"> · {rating.reason}</span> : null}
                  </li>
                );
              })}
            </ul>
            {r.payload.comment ? <p className="muted">Comment: {r.payload.comment}</p> : null}
          </div>
        ))}
    </section>
  );
}

function ReviewForm({ detail, notice, onChanged, reviewer }: {
  detail: CaseDetail;
  /** Message from the action that reloaded this case; the form remounts on reload, so the page keeps it. */
  notice: string | null;
  onChanged: (d: CaseDetail, notice?: string) => void;
  reviewer: ReviewerId;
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
  const [blocked, setBlocked] = useState(false);
  const [busy, setBusy] = useState(false);
  const locked = status === "submitted" || status === "approved";

  // Pass, fail and the score never disagree: a score sets the result (4-5 pass, 1-3 fail), and a result that
  // contradicts the score clears it.
  const choose = (key: string, result: ReviewResult) => {
    const score = payload.ratings[key].score;
    const keep = score !== null && score !== undefined && (result === "pass" ? score >= 4 : result === "fail" ? score < 4 : false);
    setRating(key, { result, score: keep ? score : null });
  };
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
    setBlocked(false);
    setProblems([]);
    if (e instanceof ReviewApiError) {
      if (e.code === "REVISION_CONFLICT") setConflict(true);
      if (e.code === "CONSISTENCY_BLOCKED") setBlocked(true);
      setProblems(e.problems);
      setMessage(e.message);
    } else {
      setMessage(fallback);
    }
  };

  const save = async (): Promise<number | null> => {
    setBusy(true);
    try {
      const saved = await saveReviewDraft(detail.conversation_id, revision, payload, reviewer);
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
      const done = await submitReview(detail.conversation_id, saved, reviewer);
      setRevision(done.revision);
      setStatus(done.status);
      const note = `Review submitted. It is locked until you reopen it. ${consistencySentence(done.consistency)}`;
      setMessage(note);
      setProblems([]);
      onChanged(await getReviewCase(detail.conversation_id, false, reviewer), note);
    } catch (e) {
      handleError(e, "The review could not be submitted.");
    } finally {
      setBusy(false);
    }
  };

  const approve = async () => {
    setBusy(true);
    try {
      const done = await approveReview(detail.conversation_id, revision, reviewer);
      setStatus(done.review.status);
      const note = done.created
        ? `Approved as gold record ${done.gold.gold_id} (version ${done.gold.version}).`
        : `Already approved as gold record ${done.gold.gold_id} (version ${done.gold.version}).`;
      setMessage(note);
      setProblems([]);
      setConflict(false);
      onChanged(await getReviewCase(detail.conversation_id, false, reviewer), note);
    } catch (e) {
      handleError(e, "The review could not be approved.");
    } finally {
      setBusy(false);
    }
  };

  const reopen = async () => {
    setBusy(true);
    try {
      const reopened = await reopenReview(detail.conversation_id, revision, reviewer);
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

  const verdict = reviewerVerdict(payload);
  const failedCount = Object.values(payload.ratings).filter((r) => r.result === "fail").length;

  return (
    <form className="review-form" aria-label="Review" onSubmit={(e) => e.preventDefault()}>
      <div>
        <h2 className="section-title">Your review</h2>
        <p className="muted review-intro">
          Rate this conversation yourself, from the transcript and the tool steps. An approved review becomes a gold
          record: the answer key that shows how far the automated evaluation below can be trusted.
        </p>
      </div>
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
                            onChange={() => choose(key, r)} />
                          {r === "na" ? "N/A" : r === "pass" ? "Pass" : "Fail"}
                        </label>
                      ))}
                    </span>
                    {SCORED.includes(key) ? (
                      <div className="rating-score">
                        <p className="muted rating-question">{SCORE_QUESTION[key]}</p>
                        <span id={`score-${key}`}>Score (optional)</span>
                        <span className="rating-choices" role="radiogroup" aria-labelledby={`score-${key}`}>
                          {[1, 2, 3, 4, 5].map((n) => (
                            <label key={n} className={`rating-option rating-option--${n >= 4 ? "pass" : "fail"}`}
                              title={SCORE_MEANING[n]}>
                              <input type="radio" name={`score-${key}`} checked={rating.score === n}
                                aria-label={`${n}: ${SCORE_MEANING[n]}`}
                                onChange={() => setRating(key, { score: n, result: n >= 4 ? "pass" : "fail" })} />
                              {n}
                            </label>
                          ))}
                        </span>
                        <span className="muted rating-score__meaning">
                          {rating.score ? `${rating.score}: ${SCORE_MEANING[rating.score]}` : "1 fails the customer · 3 a noticeable problem · 5 excellent. Pass is 4 or 5."}
                        </span>
                      </div>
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

      <div className="reviewer-verdict" aria-label="Your verdict for the agent">
        <span className="reviewer-verdict__label">Your verdict for the agent:</span>{" "}
        {verdict === "fail" ? <StatusPill tone="risk">Fail</StatusPill>
          : verdict === "pass" ? <StatusPill tone="ok">Pass</StatusPill>
          : <span className="tag">Not decided: rate every metric</span>}
        <span className="muted">
          {verdict === "fail" ? ` ${failedCount} metric${failedCount === 1 ? "" : "s"} failed. Any failed metric fails the conversation.`
            : verdict === "pass" ? " No metric failed." : ""}
        </span>
      </div>
      <div className="review-actions">
        {status === "submitted" ? (
          <button type="button" className="button" disabled={busy} onClick={approve}>Approve review as gold</button>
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
      {blocked ? (
        <p><Link to={CONSISTENCY_LINK}>Open Annotation Consistency to see the disagreement and resolve it</Link></p>
      ) : null}
      {conflict ? (
        <button type="button" className="button" onClick={async () => onChanged(await getReviewCase(detail.conversation_id, false, reviewer))}>
          Reload the latest version
        </button>
      ) : null}
      {status === "submitted" ? (
        <p className="muted">
          Approving confirms your review as the answer key. It does not approve the agent: your verdict for this
          conversation stays as rated above. {SIMPLIFIED_NOTE}
        </p>
      ) : null}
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

type Automated = NonNullable<CaseDetail["automated"]>;

const RESULT_TEXT: Record<string, string> = { pass: "Pass", fail: "Fail", na: "N/A", unavailable: "No result",
  error: "No result" };
const RESULT_TONE: Record<string, Tone> = { pass: "ok", fail: "risk", na: "neutral", unavailable: "warn", error: "warn" };
const AGREEMENT_TEXT = { agree: "Agree", disagree: "Disagree", not_comparable: "Cannot compare" } as const;

/** Your review beside the automated evaluation, metric by metric. Neither side is assumed to be right. */
function Comparison({ labels, auto, review, conversationId }: {
  labels: Record<string, string>; auto: Automated; review: ReviewState; conversationId: string;
}) {
  const rows = auto.metrics.map((m) => {
    const human = review.payload.ratings[m.metric_key];
    return { m, human, agree: agreement(human?.result, m.status) };
  });
  const compared = rows.filter((r) => r.agree !== "not_comparable");
  const differing = rows.filter((r) => r.agree === "disagree");
  const yours = reviewerVerdict(review.payload);
  const blind = review.status === "submitted" || review.status === "approved";
  const traceLink = `/trace-evaluation?conversation=${encodeURIComponent(conversationId)}`;
  return (
    <>
      <p className="comparison-summary" aria-label="Agreement summary">
        {compared.length === 0
          ? "Nothing can be compared yet: rate the metrics, or evaluate the conversation again."
          : differing.length === 0
            ? `You and the automated evaluation agree on all ${compared.length} metrics you both rated.`
            : `You and the automated evaluation agree on ${compared.length - differing.length} of ${compared.length} `
              + `metrics you both rated, and disagree on ${differing.length}: `
              + `${differing.map((r) => labels[r.m.metric_key] ?? r.m.metric_key).join(", ")}.`}
        {" "}Verdicts: yours {yours ? yours.toUpperCase() : "not decided"}, automated {auto.verdict}.
      </p>
      <p className="muted">
        Neither side is taken as correct. A disagreement is a case to look at: read both explanations and the evidence.
        {blind ? "" : " Your review is not submitted yet, so this compares your saved draft."}
      </p>
      {auto.current_logic === false ? (
        <p className="older-logic" role="note">
          The automated result was made with older logic ({auto.evaluator_version} / {auto.rubric_version}). Evaluate the
          conversation again in Trace &amp; Evaluation before drawing conclusions.
        </p>
      ) : null}
      <ul className="comparison-list" aria-label="Your review and the automated evaluation">
        {rows.map(({ m, human, agree }) => (
          <li key={m.metric_key} className={`comparison comparison--${agree}`}>
            <div className="comparison__head">
              <strong>{labels[m.metric_key] ?? m.metric_key}</strong>
              <StatusPill tone={agree === "disagree" ? "warn" : agree === "agree" ? "ok" : "neutral"}>{AGREEMENT_TEXT[agree]}</StatusPill>
            </div>
            <div className="comparison__side">
              <span className="comparison__who">You</span>
              {human?.result ? <StatusPill tone={RESULT_TONE[human.result]}>{RESULT_TEXT[human.result]}</StatusPill>
                : <span className="tag">Not rated</span>}
              {human?.score ? <span className="muted">score {human.score} of 5</span> : null}
              {human?.reason ? <span className="comparison__reason">{human.reason}</span> : null}
            </div>
            <div className="comparison__side">
              <span className="comparison__who">Automated</span>
              <StatusPill tone={RESULT_TONE[m.status] ?? "neutral"}>{RESULT_TEXT[m.status] ?? m.status}</StatusPill>
              {m.method ? <MethodTag method={m.method} help={METHOD_HELP[m.method]} /> : null}
              {m.score !== null && m.score !== undefined ? <span className="muted">judge score {m.score} of 5</span> : null}
              {m.reason ? <span className="comparison__reason">{m.reason}</span> : null}
              {m.evidence_refs && m.evidence_refs.length > 0 ? (
                <Link className="comparison__evidence" to={traceLink}>
                  Evidence: {m.evidence_refs.length} item{m.evidence_refs.length === 1 ? "" : "s"} in the trace
                </Link>
              ) : null}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}

/** auto: undefined until the reviewer asks for it, null when the conversation has no evaluation. */
function AutomatedReveal({ labels, auto, loading, failed, onReveal, review, conversationId }: {
  labels: Record<string, string>; auto: Automated | null | undefined; loading: boolean; failed: string | null;
  onReveal: () => void; review: ReviewState; conversationId: string;
}) {
  const blind = review.status === "submitted" || review.status === "approved";
  return (
    <section className="automated-reveal" aria-labelledby="automated-heading">
      <h2 id="automated-heading" className="section-title">Automated evaluation</h2>
      {auto === undefined ? (
        <>
          <p className="muted">
            What the rule checks and the AI judge decided. It stays hidden until you ask, so it does not sway your review:
            {blind ? " your review is submitted, so you can now compare them side by side." : " rate first, then compare."}
          </p>
          <button type="button" className="button button--secondary" onClick={onReveal} disabled={loading}>
            {loading ? "Loading…" : "Show the automated evaluation"}</button>
          {failed ? <p role="alert" className="form-error">{failed}</p> : null}
        </>
      ) : auto === null ? (
        <p className="muted">This conversation has not been evaluated yet. Evaluate it in Trace &amp; Evaluation to compare.</p>
      ) : (
        <>
          <p className="muted">Read only. Your review above is stored separately and is what becomes gold.</p>
          <p>
            Verdict: <strong>{auto.verdict}</strong> · judge: {auto.judge_mode.replace(/_/g, " ")}
            {auto.critical_failure ? " · critical failure" : ""}
            {auto.evaluator_version ? ` · ${auto.evaluator_version}` : ""}
          </p>
          <Comparison labels={labels} auto={auto} review={review} conversationId={conversationId} />
        </>
      )}
    </section>
  );
}

/** Human review. Reviewers rate from the transcript and trace; automated results stay hidden until requested. */
export function AnnotationPage() {
  const [params, setParams] = useSearchParams();
  const selected = params.get("case");
  // Who is reviewing (no sign-in in the proof of concept). Shared with the Annotation Consistency tab.
  const [reviewer, setReviewerState] = useState<ReviewerId>(loadReviewer);
  const chooseReviewer = (id: ReviewerId) => {
    saveReviewer(id);
    setReviewerState(id);
    setDetail(null);
    setAutomated(null);
    setNotice(null);
  };
  const view = params.get("view") === "gold" ? "gold" : "review";
  const [queue, setQueue] = useState<Awaited<ReturnType<typeof listReviewCases>> | null>(null);
  // The review queue can be folded away to give the transcript and the rating form more room.
  const [queueOpen, setQueueOpen] = useState(true);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  // A failed case load is tied to the case it was for, so choosing another case clears it.
  const [caseFailed, setCaseFailed] = useState<{ id: string; message: string } | null>(null);
  // The automated result is fetched only on request and belongs to the case it was opened for, so a new case
  // starts hidden again and saving a review (which reloads the case) does not hide it.
  const [automated, setAutomated] = useState<{ id: string; data: Automated | null } | null>(null);
  const [revealing, setRevealing] = useState(false);
  const [revealFailed, setRevealFailed] = useState<{ id: string; text: string } | null>(null);
  const reveal = async (id: string) => {
    setRevealing(true);
    setRevealFailed(null);
    try {
      setAutomated({ id, data: (await getReviewCase(id, true, reviewer)).automated ?? null });
    } catch (e) {
      setRevealFailed({ id, text: e instanceof Error ? e.message : "The automated evaluation could not be loaded." });
    } finally {
      setRevealing(false);
    }
  };
  const [notice, setNotice] = useState<{ caseId: string; text: string } | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        await seedReview();
        const loaded = await listReviewCases(reviewer);
        if (active) setQueue(loaded);
      } catch {
        if (active) setError("Could not load the review queue. Check that the API is running.");
      }
    })();
    return () => {
      active = false;
    };
  }, [reviewer]);

  useEffect(() => {
    if (!selected) return;
    let active = true;
    getReviewCase(selected, false, reviewer)
      .then((d) => { if (active) setDetail(d); })
      .catch((e: unknown) => {
        if (active) setCaseFailed({ id: selected, message: e instanceof Error ? e.message : "This case could not be loaded." });
      });
    return () => { active = false; };
  }, [selected, reviewer]);

  const refresh = async (d: CaseDetail, text?: string) => {
    setNotice(text ? { caseId: d.conversation_id, text } : null);
    setDetail(d);
    setQueue(await listReviewCases(reviewer));
  };

  return (
    <div className={`annotation-page${view === "review" ? " agent-page" : ""}`}>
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
      {view === "review" ? (
        <div className="reviewer-bar">
          <label className="field reviewer-bar__field">
            <span>Reviewing as</span>
            <select value={reviewer} onChange={(e) => chooseReviewer(e.target.value as ReviewerId)}>
              {REVIEWERS.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
          </label>
          <p className="muted reviewer-bar__note">
            Each reviewer keeps a separate review. Fictional identities for the demonstration: there is no sign-in.
          </p>
        </div>
      ) : null}
      {view === "gold" ? <GoldDatasetView /> : null}
      {view === "review" && error ? <ErrorState title="Review unavailable" detail={error} retry /> : null}
      {view === "review" && !queue && !error ? <LoadingState label="Loading review queue…" /> : null}
      {view === "review" && queue ? (
        <div className={`review-layout${queueOpen ? "" : " review-layout--collapsed"}`}>
          <Queue items={queue.cases} counts={queue.counts} selected={selected} open={queueOpen}
            onToggle={() => setQueueOpen((open) => !open)} />
          {!selected ? (
            <EmptyState title="Select a case">
              <p>Choose a case to read its transcript and rate it.</p>
            </EmptyState>
          ) : caseFailed?.id === selected ? (
            <ErrorState title="Case unavailable" detail={`${caseFailed.message} Choose a case from the queue.`} />
          ) : detail && detail.conversation_id === selected && (detail.reviewer_id ?? reviewer) === reviewer ? (
            <>
              <Evidence detail={detail} />
              <aside className="agent-side" aria-label="Rating">
                <ReviewForm key={`${reviewer}-${detail.conversation_id}-${detail.review.revision}-${detail.review.status}`} detail={detail}
                  notice={notice?.caseId === detail.conversation_id ? notice.text : null} onChanged={refresh} reviewer={reviewer} />
                {detail.consistency ? <ConsistencyPanel consistency={detail.consistency} /> : null}
                {detail.other_reviews ? <OtherReviewsPanel other={detail.other_reviews} labels={detail.metric_labels} /> : null}
                <AutomatedReveal labels={detail.metric_labels} loading={revealing}
                  failed={revealFailed?.id === detail.conversation_id ? revealFailed.text : null} auto={automated?.id === detail.conversation_id ? automated.data : undefined}
                  onReveal={() => reveal(detail.conversation_id)} review={detail.review}
                  conversationId={detail.conversation_id} />
              </aside>
            </>
          ) : <LoadingState label="Loading case…" />}
        </div>
      ) : null}
    </div>
  );
}
