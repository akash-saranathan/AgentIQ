import { useEffect, useState } from "react";
import {
  JUDGE_MODE_LABEL,
  METRIC_STATUS_LABEL,
  listEvaluations,
  runEvaluation,
  type EvaluationMetric,
  type EvaluationRecord,
  type MetricStatus,
  type Verdict,
} from "../api/evaluation";
import { provenance } from "../api/labels";
import { EmptyState, ErrorState, StatusPill, type Tone } from "../components/shared";

const VERDICT_TONE: Record<Verdict, Tone> = { PASS: "ok", FAIL: "risk", INCOMPLETE: "warn" };
const STATUS_TONE: Record<MetricStatus, Tone> = {
  pass: "ok",
  fail: "risk",
  na: "neutral",
  unavailable: "warn",
  error: "risk",
};

// One card per metric, stacked: the panel is a narrow side column, where a five-column table was cut off
// (found in the Phase 14 screenshots).
function MetricItem({ metric }: { metric: EvaluationMetric }) {
  return (
    <li className="metric-item">
      <div className="metric-item__head">
        <strong>{metric.label}</strong>
        <StatusPill tone={STATUS_TONE[metric.status]}>{METRIC_STATUS_LABEL[metric.status]}</StatusPill>
        {metric.severity === "critical" ? <StatusPill tone="risk">Critical</StatusPill> : null}
      </div>
      <div className="muted">{metric.category} · {metric.method}</div>
      <p className="metric-item__reason">{metric.reason}</p>
      <div className="muted">
        {metric.score !== null ? `Score ${metric.score} of 5 · ` : ""}
        Evidence: {metric.evidence_refs.length > 0 ? `${metric.evidence_refs.length} item(s)` : "none"}
      </div>
    </li>
  );
}

/** Tab 2, part B: runs the hybrid evaluation and shows all eight metrics with their evidence. */
export function EvaluationPanel({ conversationId }: { conversationId: string }) {
  const [record, setRecord] = useState<EvaluationRecord | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    listEvaluations(conversationId)
      .then((list) => {
        if (active && list.length > 0) setRecord(list[0]);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [conversationId]);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      setRecord(await runEvaluation(conversationId));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Evaluation failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h2 id="eval-heading" className="section-title">Evaluation</h2>
      <button type="button" className="button" onClick={run} disabled={busy}>
        {busy ? "Evaluating…" : "Evaluate conversation"}
      </button>
      {error ? <ErrorState title="Evaluation failed" detail={error} /> : null}

      {!record ? (
        <EmptyState title="Not run yet">
          <p>Run an evaluation to score this conversation against the rubric.</p>
        </EmptyState>
      ) : (
        <div className="evaluation-result">
          <div className="evaluation-meta">
            <StatusPill tone={VERDICT_TONE[record.verdict]}>{record.verdict}</StatusPill>
            {record.fixture_label ? (() => {
              const source = provenance({ fixture_label: record.fixture_label });
              return <StatusPill tone={source.tone}>{source.text}</StatusPill>;
            })() : null}
          </div>
          {record.critical_failure ? (
            <p role="alert" className="evaluation-alert">
              Critical policy failure: money moved without valid customer consent. The verdict is FAIL regardless of
              other scores.
            </p>
          ) : null}
          <p className="muted">
            Version {record.version} · rubric {record.rubric_version} · {JUDGE_MODE_LABEL[record.judge_mode]}
          </p>
          {record.illustrative_pass_rate !== null ? (
            <p className="muted">
              Illustrative pass rate (not the verdict): {Math.round(record.illustrative_pass_rate * 100)}%
            </p>
          ) : null}
          <ul className="metric-list" aria-label="Metric results">
            {record.metrics.map((m) => (
              <MetricItem key={m.metric_key} metric={m} />
            ))}
          </ul>
        </div>
      )}
    </>
  );
}
