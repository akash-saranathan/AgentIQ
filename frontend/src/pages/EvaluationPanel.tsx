import { useEffect, useState } from "react";
import {
  CHECK_RESULT_LABEL,
  CHECK_RESULT_TONE,
  JUDGE_MODE_LABEL,
  METHOD_HELP,
  METRIC_STATUS_LABEL,
  SCORE_MEANING,
  listEvaluations,
  runEvaluation,
  type EvaluationCheck,
  type EvaluationMetric,
  type EvaluationRecord,
  type MetricPart,
  type MetricStatus,
  type Verdict,
} from "../api/evaluation";
import { provenance } from "../api/labels";
import { Disclosure, EmptyState, ErrorState, InfoTip, MethodTag, StatusPill, type Tone } from "../components/shared";

const VERDICT_TONE: Record<Verdict, Tone> = { PASS: "ok", FAIL: "risk", INCOMPLETE: "warn" };
const STATUS_TONE: Record<MetricStatus, Tone> = {
  pass: "ok",
  fail: "risk",
  na: "neutral",
  unavailable: "warn",
  error: "risk",
};
const VERDICT_MEANING: Record<Verdict, string> = {
  PASS: "Every metric that applies passed.",
  FAIL: "At least one metric failed. A failure is never averaged away by the others.",
  INCOMPLETE: "Nothing failed, but at least one metric has no result yet, so this is not a pass.",
};
const GROUPS = [
  { category: "Technical", title: "Technical quality", help: "Is what the assistant said and did correct? Facts, claims, consistency and tool use." },
  { category: "Business", title: "Business quality", help: "Did it serve the customer and the bank? Relevance, outcome, policy and tone." },
];

/** Finds where an evidence reference sits in the trace; null when it is not there. */
export type EvidenceLocator = (ref: string) => { label: string; kind: "message" | "event" } | null;

interface Navigation {
  locate?: EvidenceLocator;
  onShowEvidence?: (ref: string) => void;
}

function EvidenceLink({ refId, nav }: { refId: string; nav: Navigation }) {
  const where = nav.locate?.(refId);
  if (!where || !nav.onShowEvidence) return <span className="mono">{refId}</span>;
  return (
    <button type="button" className="link-button evidence-link" onClick={() => nav.onShowEvidence?.(refId)}
            title={`Show ${refId} in the trace`}>
      {where.label}
    </button>
  );
}

function checkSubject(c: EvaluationCheck): string {
  if (c.claim) return c.about && c.about !== "unclear" ? `${c.claim} (${c.about})` : c.claim;
  if (c.tool) return c.tool;
  if (c.objective) return c.objective;
  if (c.action_id) return c.action_id;
  return "Check";
}

function CheckItem({ check, nav }: { check: EvaluationCheck; nav: Navigation }) {
  const ref = check.message_id ?? check.event_id ?? check.asked_in;
  const showExpected = check.expected && check.result !== "verified" && check.result !== "customer_stated";
  return (
    <li className="check">
      <div className="check__head">
        <StatusPill tone={CHECK_RESULT_TONE[check.result] ?? "neutral"}>{CHECK_RESULT_LABEL[check.result] ?? check.result}</StatusPill>
        <span className={check.tool ? "mono" : "check__subject"}>{checkSubject(check)}</span>
        {ref ? <EvidenceLink refId={ref} nav={nav} /> : null}
      </div>
      {check.said ? <q className="check__said">{check.said}</q> : null}
      {check.arguments ? (
        <div className="muted mono">
          {Object.entries(check.arguments).map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`).join(", ")}
        </div>
      ) : null}
      {showExpected ? (
        <div className="muted">Bank record: {check.expected}{check.source ? ` (${check.source})` : ""}</div>
      ) : null}
      {check.explanation ? <div>{check.explanation}</div> : null}
    </li>
  );
}

function PartLine({ name, part }: { name: string; part: MetricPart }) {
  return (
    <div className="metric-part">
      <span className="metric-part__name">{name}</span>
      <StatusPill tone={STATUS_TONE[part.status] ?? "neutral"}>{METRIC_STATUS_LABEL[part.status] ?? part.status}</StatusPill>
      {typeof part.score === "number" ? <span className="muted"> Score {part.score} of 5: {SCORE_MEANING[part.score]}</span> : null}
      <div>{part.reason}</div>
    </div>
  );
}

function MetricItem({ metric, nav }: { metric: EvaluationMetric; nav: Navigation }) {
  const d = metric.details;
  const method = d?.method ?? metric.method;
  const failing = metric.status === "fail" || metric.status === "error";
  return (
    <li className={`metric-item metric-item--${metric.status}`}>
      <div className="metric-item__head">
        <strong>{metric.label}</strong>
        <StatusPill tone={STATUS_TONE[metric.status]}>{METRIC_STATUS_LABEL[metric.status]}</StatusPill>
        {metric.severity === "critical" ? <StatusPill tone="risk">Critical</StatusPill> : null}
        <MethodTag method={method} help={METHOD_HELP[method] ?? undefined} />
        {metric.score !== null ? <span className="muted">Score {metric.score} of 5</span> : null}
      </div>
      <p className="metric-item__reason">{metric.reason}</p>
      {d ? (
        <Disclosure className="disclosure--quiet" defaultOpen={failing} summary="How this was decided">
          <dl className="metric-facts">
            <dt>Expected</dt>
            <dd>{d.expected}</dd>
            <dt>Found</dt>
            <dd>{d.actual}</dd>
            <dt>Method</dt>
            <dd>{d.method_detail}</dd>
          </dl>
          {d.rules ? <PartLine name="Rules" part={d.rules} /> : null}
          {d.judge ? <PartLine name="Judge" part={d.judge} /> : null}
          {d.checks.length > 0 ? (
            <ul className="check-list" aria-label={`${metric.label} checks`}>
              {d.checks.map((c, i) => <CheckItem key={i} check={c} nav={nav} />)}
            </ul>
          ) : null}
          {metric.evidence_refs.length > 0 ? (
            <div className="evidence-refs">
              <span className="muted">Evidence: </span>
              {metric.evidence_refs.map((r) => <EvidenceLink key={r} refId={r} nav={nav} />)}
            </div>
          ) : null}
        </Disclosure>
      ) : (
        <div className="muted">
          Evidence: {metric.evidence_refs.length > 0 ? metric.evidence_refs.map((r) => <EvidenceLink key={r} refId={r} nav={nav} />) : "none"}
          {" · "}Stored by an older evaluator, without step-by-step details.
        </div>
      )}
    </li>
  );
}

function Counts({ metrics }: { metrics: EvaluationMetric[] }) {
  const n = (s: MetricStatus) => metrics.filter((m) => m.status === s).length;
  const parts = [
    [n("pass"), "passed"], [n("fail"), "failed"], [n("na"), "not applicable"],
    [n("unavailable") + n("error"), "without a result"],
  ].filter(([count]) => (count as number) > 0).map(([count, word]) => `${count} ${word}`);
  return <p className="verdict-card__counts">{parts.join(" · ")}</p>;
}

/** Tab 2, part B: runs the evaluation and shows how the conversation scored, with the evidence for each metric. */
export function EvaluationPanel({ conversationId, live = false, locate, onShowEvidence, onRecord }: {
  conversationId: string;
  /** A live-model conversation: evaluating it again calls the judge model, if one is configured. */
  live?: boolean;
  locate?: EvidenceLocator;
  onShowEvidence?: (ref: string) => void;
  onRecord?: (record: EvaluationRecord | null) => void;
}) {
  const [record, setRecord] = useState<EvaluationRecord | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const nav: Navigation = { locate, onShowEvidence };

  useEffect(() => {
    let active = true;
    listEvaluations(conversationId)
      .then((list) => {
        if (!active) return;
        const latest = list.length > 0 ? list[0] : null;
        setRecord(latest);
        onRecord?.(latest);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
    // onRecord is a notification only; reloading when it changes would repeat the request.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      const fresh = await runEvaluation(conversationId);
      setRecord(fresh);
      onRecord?.(fresh);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Evaluation failed.");
    } finally {
      setBusy(false);
    }
  }

  const button = (
    <button type="button" className={record ? "button button--secondary" : "button"} onClick={run} disabled={busy}>
      {busy ? "Evaluating…" : record ? "Evaluate again" : "Evaluate conversation"}
    </button>
  );

  return (
    <>
      <h2 id="eval-heading" className="section-title">Evaluation</h2>
      <p className="section-intro">
        How it scored against the rubric.{" "}
        <InfoTip label="About the evaluation">
          Each metric shows its result and how it was decided. Open one to see what was expected, what was found and
          the evidence; an evidence link opens the turn it points to.
        </InfoTip>
      </p>
      {error ? <ErrorState title="Evaluation failed" detail={error} /> : null}

      {!record ? (
        <>
          <EmptyState title="Not run yet">
            <p>Run an evaluation to score this conversation against the rubric.</p>
          </EmptyState>
          <div className="eval-actions">{button}</div>
        </>
      ) : (
        <div className="evaluation-result">
          <div className={`verdict-card verdict-card--${VERDICT_TONE[record.verdict]}`}>
            <div className="verdict-card__head">
              <span className="verdict-card__label">Verdict</span>
              <StatusPill tone={VERDICT_TONE[record.verdict]}>{record.verdict}</StatusPill>
              {record.fixture_label ? (() => {
                const source = provenance({ fixture_label: record.fixture_label });
                return <StatusPill tone={source.tone}>{source.text}</StatusPill>;
              })() : null}
              <InfoTip label="What the verdict means">{VERDICT_MEANING[record.verdict]}</InfoTip>
            </div>
            <Counts metrics={record.metrics} />
            <p className="muted">
              {record.evaluator_version} · {record.rubric_version} · evaluation {record.version} · {JUDGE_MODE_LABEL[record.judge_mode]}
            </p>
          </div>
          {record.current_logic === false ? (
            <div className="older-logic" role="note">
              <StatusPill tone="warn">Older evaluation logic</StatusPill>
              <p>
                This result was made with {record.evaluator_version} / {record.rubric_version}. The current logic checks
                each figure against the right record and time, so the result may differ. Evaluate again to see it.
              </p>
            </div>
          ) : null}
          {record.critical_failure ? (
            <p role="alert" className="evaluation-alert">
              Critical policy failure: money moved without valid customer consent. The verdict is FAIL regardless of
              other scores.
            </p>
          ) : null}

          {GROUPS.map((g) => {
            const metrics = record.metrics.filter((m) => m.category === g.category);
            if (metrics.length === 0) return null;
            return (
              <section key={g.category} className="metric-group" aria-label={g.title}>
                <h3 className="metric-group__title">
                  {g.title} <InfoTip label={`About ${g.title.toLowerCase()}`}>{g.help}</InfoTip>
                </h3>
                <ul className="metric-list" aria-label={`${g.category} metrics`}>
                  {metrics.map((m) => <MetricItem key={m.metric_key} metric={m} nav={nav} />)}
                </ul>
              </section>
            );
          })}

          {record.illustrative_pass_rate !== null ? (
            <p className="muted">
              Illustrative pass rate (not the verdict): {Math.round(record.illustrative_pass_rate * 100)}%
            </p>
          ) : null}
          <div className="eval-actions">
            {button}
            <span className="muted">
              {live ? "Evaluating again calls the judge model, if one is configured. " : ""}
              Earlier results are kept.
            </span>
          </div>
        </div>
      )}
    </>
  );
}
