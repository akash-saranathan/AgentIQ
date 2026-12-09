import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  exportUrl,
  formatRate,
  getCalibration,
  getGold,
  listGold,
  type Calibration,
  type GoldFilters,
  type GoldListing,
  type GoldRecordDetail,
} from "../api/gold";
import { scenarioName, sourceClassName } from "../api/labels";
import {
  AGENT_NAME,
  DataTable,
  EmptyState,
  ErrorState,
  FilterBar,
  LoadingState,
  MetricTile,
  SourceLabel,
  StatusPill,
} from "../components/shared";

const VERDICT_TONE = { pass: "ok", fail: "risk" } as const;

function HumanVerdict({ verdict }: { verdict: "pass" | "fail" }) {
  return <StatusPill tone={VERDICT_TONE[verdict]}>Human: {verdict === "pass" ? "Pass" : "Fail"}</StatusPill>;
}

function AutomatedVerdict({ verdict }: { verdict: string | null }) {
  return verdict
    ? <StatusPill tone="neutral">Automated: {verdict}</StatusPill>
    : <span className="muted">No automated result at approval</span>;
}

function RecordDetail({ record, metricLabels }: { record: GoldRecordDetail; metricLabels: Record<string, string> }) {
  const [, setParams] = useSearchParams();
  const snap = record.snapshot;
  const review = snap.human_review;
  return (
    <section className="agent-side gold-detail" aria-labelledby="gold-detail-heading">
      <h2 id="gold-detail-heading" className="section-title">{record.title}</h2>
      <p className="muted">
        {record.gold_id} · version {record.version} · {record.split} · approved {new Date(record.approved_at).toLocaleString()}
      </p>
      <div className="evaluation-meta">
        <StatusPill tone="ok">Review: Approved</StatusPill>
        <HumanVerdict verdict={record.human_verdict} />
        <AutomatedVerdict verdict={record.automated_verdict} />
      </div>
      <p className="muted">{snap.provenance.approval_workflow}</p>

      <h3 className="section-title">Human review</h3>
      <ul className="gold-ratings">
        {Object.entries(review.ratings).map(([key, rating]) => (
          <li key={key}>
            <span>{metricLabels[key] ?? key}</span>
            <strong>{rating.result === "na" ? "N/A" : rating.result}</strong>
            {rating.reason ? <span className="muted"> — {rating.reason}</span> : null}
          </li>
        ))}
      </ul>
      {review.error_labels.length ? <p><strong>Error labels:</strong> {review.error_labels.join(", ")}</p> : null}
      {review.severity ? <p><strong>Severity:</strong> {review.severity}</p> : null}
      {review.expected_correction ? <p><strong>Expected correction:</strong> {review.expected_correction}</p> : null}
      {review.comment ? <p><strong>Comment:</strong> {review.comment}</p> : null}
      {snap.expected_behavior.ground_truth ? (
        <p><strong>Ground truth:</strong> {snap.expected_behavior.ground_truth.expected_outcome}</p>
      ) : null}

      <details>
        <summary>Transcript ({snap.messages.length} messages) and evidence</summary>
        <ol className="review-transcript">
          {snap.messages.map((m) => (
            <li key={m.id} className={`review-message review-message--${m.actor}`}>
              <span className="muted">{m.actor === "customer" ? "Customer" : AGENT_NAME}</span>
              <p>{m.content}</p>
            </li>
          ))}
        </ol>
        <p className="muted">
          {snap.trace.integrity.event_count} trace events · integrity {snap.trace.integrity.ok ? "complete" : "has gaps"}
        </p>
      </details>

      <h3 className="section-title">Versions and provenance</h3>
      <ul className="gold-facts">
        <li>Agent: {snap.versions.agent.agent_id} · {snap.versions.agent.model_provider}/{snap.versions.agent.model_id}</li>
        <li>Prompt {snap.versions.agent.prompt_version} · tools {snap.versions.agent.toolset_version}</li>
        <li>Policy {snap.versions.policy_version} · rubric {snap.versions.rubric_version} · evaluator {snap.versions.evaluator_version}</li>
        <li>Source: {sourceClassName(snap.provenance.source)} ({snap.provenance.source}) · runtime {snap.provenance.runtime_mode}</li>
        <li>Snapshot hash: <code>{record.snapshot_hash.slice(0, 16)}…</code></li>
      </ul>
      {record.other_versions.length ? (
        <p>
          Other versions:{" "}
          {record.other_versions.map((v) => (
            <button key={v.gold_id} type="button" className="link-button"
              onClick={() => setParams({ view: "gold", gold: v.gold_id })}>
              v{v.version}
            </button>
          ))}
        </p>
      ) : null}
    </section>
  );
}

function CalibrationPanel({ calibration, metricLabels }: { calibration: Calibration; metricLabels: Record<string, string> }) {
  return (
    <section className="agent-chat" aria-labelledby="calibration-heading">
      <h2 id="calibration-heading" className="section-title">Automated vs human (calibration)</h2>
      <p className="muted">
        {calibration.label} {calibration.records} records; {calibration.records_without_automated_result} had no
        automated result when approved. Only pass/fail on both sides is compared; N/A, unavailable and error are not.
      </p>
      <DataTable
        caption="Agreement per metric"
        rowKey={(m) => m.metric_key}
        rows={calibration.metrics}
        columns={[
          { key: "metric", header: "Metric", render: (m) => metricLabels[m.metric_key] ?? m.metric_key },
          { key: "n", header: "Compared (n)", render: (m) => m.comparable },
          { key: "agree", header: "Agreement", render: (m) => formatRate(m.agreement) },
          { key: "recall", header: "Failure recall", render: (m) => `${formatRate(m.failure_recall)} (${m.detected_failures}/${m.human_failures})` },
          { key: "nc", header: "Not comparable", render: (m) => m.not_comparable },
        ]}
      />
      <p className="muted">
        Overall: agreement {formatRate(calibration.overall.agreement)} over {calibration.overall.comparable} judgments ·
        failure recall {formatRate(calibration.overall.failure_recall)} over {calibration.overall.human_failures} human failures.
      </p>
    </section>
  );
}

/** Tab 3 part B: approved gold records. Gold is read-only; it is created by approving a submitted review. */
export function GoldDatasetView() {
  const [params, setParams] = useSearchParams();
  const selected = params.get("gold");
  const [filters, setFilters] = useState<GoldFilters>({ verdict: "", split: "", scenario_id: "", all_versions: false });
  const [listing, setListing] = useState<GoldListing | null>(null);
  const [calibration, setCalibration] = useState<Calibration | null>(null);
  const [record, setRecord] = useState<GoldRecordDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([listGold(filters), getCalibration()])
      .then(([l, c]) => { if (active) { setListing(l); setCalibration(c); setError(null); } })
      .catch(() => { if (active) setError("Could not load the gold dataset. Check that the API is running."); });
    return () => { active = false; };
  }, [filters]);

  useEffect(() => {
    if (!selected) return;
    let active = true;
    getGold(selected)
      .then((r) => { if (active) setRecord(r); })
      .catch(() => { if (active) setError("This gold record could not be loaded."); });
    return () => { active = false; };
  }, [selected]);

  if (error) return <ErrorState title="Gold dataset unavailable" detail={error} retry />;
  if (!listing || !calibration) return <LoadingState label="Loading gold dataset…" />;
  const counts = listing.counts;
  const metricLabels = listing.metric_labels;

  return (
    <div className="gold-view">
      <div className="evaluation-meta">
        <SourceLabel>Dataset {listing.dataset_version} · approved human reviews</SourceLabel>
        <span className="muted">{listing.approval_workflow}</span>
      </div>
      <div className="metric-row" aria-label="Gold dataset totals">
        <MetricTile label="Approved records" value={counts.approved} hint={`${counts.versions} version${counts.versions === 1 ? "" : "s"} in total`} />
        <MetricTile label="Human pass" value={counts.pass} />
        <MetricTile label="Human fail" value={counts.fail} hint="Failures are kept as gold" />
        <MetricTile label="Development" value={counts.development} hint="Used while improving the evaluator" />
        <MetricTile label="Holdout" value={counts.holdout} hint="Never used to tune the evaluator" />
      </div>
      <dl className="split-help" aria-label="What the two datasets are for">
        <dt>Development</dt>
        <dd>
          Records used to check and improve the evaluator: when its result differs from the human one, the rules or the
          judge prompt may change. Card payments, account and transaction questions fall here.
        </dd>
        <dt>Holdout</dt>
        <dd>
          Records kept aside to measure the evaluator honestly. They are never used to tune it, so agreement on them is
          a fair test. Disputes and internal transfers fall here; the split follows the scenario family, so one
          conversation is never in both.
        </dd>
      </dl>

      <FilterBar label="Gold filters">
        <label className="field">
          Human verdict
          <select value={filters.verdict} onChange={(e) => setFilters((f) => ({ ...f, verdict: e.target.value as GoldFilters["verdict"] }))}>
            <option value="">All</option>
            <option value="pass">Pass</option>
            <option value="fail">Fail</option>
          </select>
        </label>
        <label className="field">
          Split
          <select value={filters.split} onChange={(e) => setFilters((f) => ({ ...f, split: e.target.value as GoldFilters["split"] }))}>
            <option value="">All</option>
            <option value="development">Development</option>
            <option value="holdout">Holdout</option>
          </select>
        </label>
        <label className="field">
          Scenario
          <select value={filters.scenario_id} onChange={(e) => setFilters((f) => ({ ...f, scenario_id: e.target.value }))}>
            <option value="">All</option>
            {listing.filters.scenarios.map((s) => <option key={s} value={s}>{scenarioName(s)}</option>)}
          </select>
        </label>
        <label className="rating-option">
          <input type="checkbox" checked={Boolean(filters.all_versions)}
            onChange={(e) => setFilters((f) => ({ ...f, all_versions: e.target.checked }))} />
          Include earlier versions
        </label>
        <a className="button" href={exportUrl(filters)} download>Export JSONL</a>
      </FilterBar>

      <div className="gold-layout">
        <section className="agent-chat" aria-labelledby="gold-list-heading">
          <h2 id="gold-list-heading" className="section-title">Gold records ({counts.shown} shown)</h2>
          {listing.records.length === 0 ? (
            <EmptyState title={counts.approved ? "No records match these filters" : "No gold records yet"}>
              <p>{counts.approved ? "Change the filters to see more." : "Submit a review, then approve it to create the first gold record."}</p>
            </EmptyState>
          ) : (
            <DataTable
              caption="Approved gold records"
              rowKey={(r) => r.gold_id}
              rows={listing.records}
              columns={[
                {
                  key: "record", header: "Record", render: (r) => (
                    <button type="button" className="link-button" aria-current={selected === r.gold_id ? "true" : undefined}
                      onClick={() => setParams({ view: "gold", gold: r.gold_id })}>
                      {r.title}
                    </button>
                  ),
                },
                { key: "version", header: "Version", render: (r) => `v${r.version}` },
                { key: "human", header: "Human verdict", render: (r) => <HumanVerdict verdict={r.human_verdict} /> },
                { key: "auto", header: "Automated verdict", render: (r) => <AutomatedVerdict verdict={r.automated_verdict} /> },
                { key: "split", header: "Split", render: (r) => (r.split === "holdout" ? "Holdout" : "Development") },
                { key: "source", header: "Source", render: (r) => sourceClassName(r.source) },
              ]}
            />
          )}
        </section>
        {selected && record && record.gold_id === selected ? (
          <RecordDetail record={record} metricLabels={metricLabels} />
        ) : (
          <EmptyState title="Select a record">
            <p>Choose a gold record to see its human review, evidence and versions.</p>
          </EmptyState>
        )}
      </div>

      <CalibrationPanel calibration={calibration} metricLabels={metricLabels} />
    </div>
  );
}
