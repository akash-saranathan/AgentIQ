import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  READINESS_TEXT,
  getPreprod,
  getPreprodFailures,
  pct,
  pp,
  seedPreprod,
  type Band,
  type FailureItem,
  type PreprodDashboard,
  type PreprodQuery,
  type ReadinessStatus,
} from "../api/analytics";
import { DataTable, EmptyState, ErrorState, FilterBar, LoadingState, MetricTile, SourceLabel, StatusPill, type Tone }
  from "../components/shared";
import { PageHeader } from "./PageHeader";
import { scenarioName } from "../api/labels";

const QUERY_KEYS = ["candidate", "baseline", "source", "scenario", "cohort", "date_from", "date_to",
  "rubric_version"] as const;


// Shown until the dashboard answers with its own label, so the source is never missing from the page.
const LOADING_SOURCE: Record<string, string> = {
  seeded: "Illustrative seeded data: scripted conversations with planted defects, not live results",
  executed: "Executed test runs from Live Testing (live model)",
  all: "Mixed sources: illustrative seeded and executed conversations",
};

const READINESS_TONE: Record<ReadinessStatus, Tone> = {
  ready: "ok", needs_review: "warn", insufficient_evidence: "neutral", not_ready: "risk",
};
const READINESS_ICON: Record<ReadinessStatus, string> = {
  ready: "✓", needs_review: "!", insufficient_evidence: "?", not_ready: "✕",
};
const BAND: Record<Band, { tone: Tone; icon: string; text: string }> = {
  healthy: { tone: "ok", icon: "✓", text: "Healthy" },
  soft: { tone: "warn", icon: "!", text: "Soft breach" },
  hard: { tone: "risk", icon: "✕", text: "Hard breach" },
  no_data: { tone: "neutral", icon: "–", text: "No data" },
};

function BandPill({ band }: { band: Band }) {
  const b = BAND[band];
  return <StatusPill tone={b.tone}><span aria-hidden="true">{b.icon}</span> {b.text}</StatusPill>;
}

function counts(m: { pass: number; denominator: number; na: number; unavailable: number; error: number }) {
  const extra = [m.na ? `${m.na} N/A` : "", m.unavailable ? `${m.unavailable} unavailable` : "",
    m.error ? `${m.error} error` : ""].filter(Boolean);
  return `${m.pass} of ${m.denominator} passed${extra.length ? `; ${extra.join(", ")} not scored` : ""}`;
}

/** Dot plot: each metric's pass rate for the candidate (filled dot) and baseline (hollow dot) on one shared axis,
 *  with that metric's healthy and hard bounds marked. Values are also written beside each row. */
function MetricComparison({ data }: { data: PreprodDashboard }) {
  const cand = data.candidate.metrics;
  const base = data.baseline?.metrics;
  const rates = [...cand, ...(base ?? [])].map((m) => m.rate).filter((r): r is number => r !== null);
  const lowest = Math.min(80, ...rates.map((r) => Math.floor((r * 100 - 2) / 5) * 5));
  const lo = Math.max(0, lowest);
  const x = (value: number) => `${((value - lo) / (100 - lo)) * 100}%`;
  const ticks = Array.from({ length: (100 - lo) / 5 + 1 }, (_, i) => lo + i * 5);
  const delta = new Map(data.comparison?.metrics.map((m) => [m.metric_key, m.delta_pp]) ?? []);
  return (
    <div className="viz">
      <div className="viz-legend" aria-hidden="true">
        <span><span className="viz-dot viz-dot--candidate" /> Candidate {data.candidate.agent_version}</span>
        {data.baseline ? <span><span className="viz-dot viz-dot--baseline" /> Baseline {data.baseline.agent_version}</span> : null}
        <span><span className="viz-bound viz-bound--healthy" /> Healthy from</span>
        <span><span className="viz-bound viz-bound--hard" /> Hard breach below</span>
      </div>
      <ul className="viz-rows" aria-label="Metric pass rates">
        {cand.map((m, i) => {
          const b = base?.[i];
          const points = [m.rate, b?.rate ?? null].filter((r): r is number => r !== null).map((r) => r * 100);
          return (
            <li key={m.metric_key} className="viz-row" tabIndex={0}
              aria-label={`${m.label}: candidate ${pct(m.rate)} (${counts(m)})${b ? `, baseline ${pct(b.rate)} (${counts(b)})` : ""}; ${BAND[m.band].text}`}>
              <span className="viz-row__label">{m.label}</span>
              <span className="viz-track">
                <span className="viz-bound viz-bound--healthy" style={{ left: x(m.threshold.healthy_min) }} />
                <span className="viz-bound viz-bound--hard" style={{ left: x(m.threshold.soft_min) }} />
                {points.length === 2 ? (
                  <span className="viz-link" style={{ left: x(Math.min(...points)), width: `calc(${x(Math.max(...points))} - ${x(Math.min(...points))})` }} />
                ) : null}
                {b && b.rate !== null ? <span className="viz-dot viz-dot--baseline viz-dot--plot" style={{ left: x(b.rate * 100) }} /> : null}
                {m.rate !== null ? <span className="viz-dot viz-dot--candidate viz-dot--plot" style={{ left: x(m.rate * 100) }} /> : null}
              </span>
              <span className="viz-row__values">
                <strong>{pct(m.rate)}</strong>
                {b ? <span className="muted"> vs {pct(b.rate)} · {pp(delta.get(m.metric_key) ?? null)}</span> : null}
              </span>
              <BandPill band={m.band} />
              <span className="viz-tip" role="tooltip">
                <strong>{m.label}</strong>
                <span>{m.definition}</span>
                <span>Candidate: {pct(m.rate)}, {counts(m)}.</span>
                {b ? <span>Baseline: {pct(b.rate)}, {counts(b)}.</span> : null}
                <span>Healthy from {m.threshold.healthy_min}%; hard breach below {m.threshold.soft_min}%.</span>
              </span>
            </li>
          );
        })}
      </ul>
      <div className="viz-axis" aria-hidden="true">
        <span />
        <span className="viz-axis__track">
          {ticks.map((t) => <span key={t} style={{ left: x(t) }}>{t}%</span>)}
        </span>
      </div>
    </div>
  );
}

function MetricTable({ data }: { data: PreprodDashboard }) {
  const base = new Map(data.baseline?.metrics.map((m) => [m.metric_key, m]) ?? []);
  const delta = new Map(data.comparison?.metrics.map((m) => [m.metric_key, m.delta_pp]) ?? []);
  return (
    <DataTable caption="Metric pass rates (pass ÷ (pass + fail))" rowKey={(m) => m.metric_key} rows={data.candidate.metrics}
      columns={[
        { key: "metric", header: "Metric", render: (m) => m.label },
        { key: "cand", header: `Candidate ${data.candidate.agent_version ?? ""}`, render: (m) => `${pct(m.rate)} (${counts(m)})` },
        { key: "base", header: "Baseline", render: (m) => { const b = base.get(m.metric_key); return b ? `${pct(b.rate)} (${counts(b)})` : "—"; } },
        { key: "delta", header: "Change", render: (m) => (data.baseline ? pp(delta.get(m.metric_key) ?? null) : "—") },
        { key: "bounds", header: "Healthy / hard below", render: (m) => `${m.threshold.healthy_min}% / ${m.threshold.soft_min}%` },
        { key: "band", header: "Status", render: (m) => <BandPill band={m.band} /> },
      ]} />
  );
}

/** One bar per scenario: the conversation pass rate on a 0–100% axis, with the counts written beside it. */
function ScenarioBars({ data }: { data: PreprodDashboard }) {
  if (!data.by_scenario.length) return <p className="muted">No conversations match these filters.</p>;
  return (
    <ul className="viz-rows viz-rows--bars" aria-label="Conversation pass rate by scenario">
      {data.by_scenario.map((s) => (
        <li key={s.scenario_id} className="viz-row" tabIndex={0}
          aria-label={`${scenarioName(s.scenario_id)}: ${pct(s.pass_rate)}, ${s.passed} of ${s.passed + s.failed} complete passed, ${s.incomplete} incomplete, ${s.critical_failures} critical`}>
          <span className="viz-row__label">{scenarioName(s.scenario_id)}</span>
          <span className="viz-track viz-track--bar">
            {s.pass_rate !== null ? <span className="viz-bar" style={{ width: `${s.pass_rate * 100}%` }} /> : null}
          </span>
          <span className="viz-row__values">
            <strong>{pct(s.pass_rate)}</strong> <span className="muted">· {s.passed} of {s.passed + s.failed}</span>
            {s.critical_failures ? <span className="viz-critical"> · {s.critical_failures} critical</span> : null}
          </span>
          <span className="viz-tip" role="tooltip">
            <strong>{scenarioName(s.scenario_id)}</strong>
            <span>{s.evaluated} evaluated of {s.conversations}: {s.passed} passed, {s.failed} failed, {s.incomplete} incomplete.</span>
            <span>Pass rate = passed ÷ (passed + failed). Incomplete evaluations are not counted.</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

export function FailureRow({ item }: { item: FailureItem }) {
  return (
    <li className="failure-item">
      <div>
        <strong>{item.case_key ?? item.conversation_id}</strong>
        <span className="muted"> · {scenarioName(item.scenario_id)} · {item.cohort} · {item.run_date}</span>
        {item.severity === "critical" ? <> <StatusPill tone="risk"><span aria-hidden="true">✕</span> Critical</StatusPill></> : null}
      </div>
      <div>{item.reason}</div>
      <div className="failure-item__links">
        <Link to={`/trace-evaluation?conversation=${encodeURIComponent(item.conversation_id)}`}>Open trace and evaluation</Link>
        {" · "}
        <Link to={`/annotation?case=${encodeURIComponent(item.conversation_id)}`}>Review in Annotation</Link>
      </div>
    </li>
  );
}

function FailureGroup({ group, query }: { group: PreprodDashboard["top_failures"][number]; query: PreprodQuery }) {
  const [all, setAll] = useState<FailureItem[] | null>(null);
  const [loading, setLoading] = useState(false);
  const shown = all ?? group.examples;
  const more = async () => {
    setLoading(true);
    try {
      setAll((await getPreprodFailures({ ...query, metric: group.metric_key })).failures);
    } finally {
      setLoading(false);
    }
  };
  return (
    <details className="failure-group">
      <summary>
        <strong>{group.label}</strong>: {group.count} failed {group.count === 1 ? "conversation" : "conversations"}
        {group.critical ? <span className="viz-critical"> ({group.critical} critical)</span> : null}
        <span className="muted"> · {pct(group.share)} of all failures</span>
      </summary>
      <ul className="failure-list">{shown.map((f) => <FailureRow key={f.evaluation_id + f.metric_key} item={f} />)}</ul>
      {all === null && group.count > group.examples.length ? (
        <button type="button" className="button button--secondary" onClick={more} disabled={loading}>
          {loading ? "Loading…" : `Show all ${group.count}`}
        </button>
      ) : null}
    </details>
  );
}

export function PreproductionPage() {
  const [params, setParams] = useSearchParams();
  const [seeded, setSeeded] = useState(false);
  const [data, setData] = useState<PreprodDashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [asTable, setAsTable] = useState(false);
  const query: PreprodQuery = {};
  for (const key of QUERY_KEYS) {
    const value = params.get(key);
    if (value !== null) query[key] = value;
  }
  const queryKey = JSON.stringify(query);

  useEffect(() => {
    let active = true;
    seedPreprod().then(() => { if (active) setSeeded(true); })
      .catch(() => { if (active) setError("The illustrative dataset could not be prepared. Check that the API is running."); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!seeded) return;
    let active = true;
    getPreprod(JSON.parse(queryKey) as PreprodQuery)
      .then((d) => { if (active) { setData(d); setError(null); } })
      .catch((e: Error) => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [seeded, queryKey]);

  const setFilter = (key: (typeof QUERY_KEYS)[number], value: string | null) => setParams((current) => {
    const next = new URLSearchParams(current);
    if (value === null) next.delete(key);
    else next.set(key, value);
    return next;
  });

  const header = (
    <PageHeader title="Pre-production"
      description="Is this assistant version ready to release, and which failures need fixing first? Every number is computed from stored evaluations."
      meta={<SourceLabel>{data?.source_label.text ?? LOADING_SOURCE[query.source ?? "seeded"] ?? LOADING_SOURCE.seeded}</SourceLabel>} />
  );
  // The title and source label show at once; the dataset is built on the first visit, which takes a few seconds.
  // A bad link (an unknown version or a malformed date in the URL) must not be a dead end: offer the way back.
  const badFilters = seeded && params.size > 0;
  if (error && !data) return (
    <>
      {header}
      <ErrorState title="Pre-production unavailable" detail={error} retry={!badFilters} />
      {badFilters ? (
        <p><button type="button" className="button button--secondary" onClick={() => setParams(new URLSearchParams())}>
          Reset filters</button></p>
      ) : null}
    </>
  );
  if (!data) return <>{header}<LoadingState label="Preparing the illustrative dataset (first visit only)…" /></>;

  const { candidate, baseline, readiness, options, filters } = data;
  const status = readiness.status;
  return (
    <>
      {header}

      <div className="preprod-filters-wrap"><FilterBar label="Dashboard filters">
        <label className="field">Candidate version
          <select value={filters.candidate_version ?? ""} onChange={(e) => setFilter("candidate", e.target.value)}>
            {options.agent_versions.map((v) => <option key={v} value={v}>{v}</option>)}
          </select>
        </label>
        <label className="field">Compare with
          <select value={filters.baseline_version ?? ""} onChange={(e) => setFilter("baseline", e.target.value)}>
            <option value="">No comparison</option>
            {options.agent_versions.filter((v) => v !== filters.candidate_version).map((v) => <option key={v} value={v}>{v}</option>)}
          </select>
        </label>
        <label className="field">Source
          <select value={filters.source} onChange={(e) => setFilter("source", e.target.value)}>
            <option value="seeded">Illustrative seeded</option>
            <option value="executed">Executed test runs</option>
            <option value="all">All sources (mixed)</option>
          </select>
        </label>
        <label className="field">Scenario
          <select value={filters.scenario_id ?? ""} onChange={(e) => setFilter("scenario", e.target.value || null)}>
            <option value="">All scenarios</option>
            {options.scenarios.map((s) => <option key={s} value={s}>{scenarioName(s)}</option>)}
          </select>
        </label>
        <label className="field">Cohort
          <select value={filters.cohort ?? ""} onChange={(e) => setFilter("cohort", e.target.value || null)}>
            <option value="">Both cohorts</option>
            <option value="normal">Normal customers</option>
            <option value="abnormal">Abnormal customers</option>
          </select>
        </label>
        <label className="field">From
          <input type="date" value={filters.date_from ?? ""} min={options.date_min ?? undefined} max={options.date_max ?? undefined}
            onChange={(e) => setFilter("date_from", e.target.value || null)} />
        </label>
        <label className="field">To
          <input type="date" value={filters.date_to ?? ""} min={options.date_min ?? undefined} max={options.date_max ?? undefined}
            onChange={(e) => setFilter("date_to", e.target.value || null)} />
        </label>
        <label className="field">Rubric version
          <select value={filters.rubric_version ?? ""} onChange={(e) => setFilter("rubric_version", e.target.value || null)}>
            <option value="">All rubric versions</option>
            {options.rubric_versions.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
        </label>
        <button type="button" className="button button--secondary" onClick={() => setParams(new URLSearchParams())}>Reset filters</button>
      </FilterBar></div>
      {error ? <p role="alert" className="form-error">{error}</p> : null}

      <section className={`readiness readiness--${READINESS_TONE[status]}`} aria-labelledby="readiness-heading">
        <h2 id="readiness-heading" className="section-title">
          Readiness of {candidate.agent_version ?? "—"}:{" "}
          <StatusPill tone={READINESS_TONE[status]}><span aria-hidden="true">{READINESS_ICON[status]}</span> {READINESS_TEXT[status]}</StatusPill>
        </h2>
        <ul className="readiness__reasons">
          {readiness.reasons.map((r) => <li key={r.text} className={`reason reason--${r.level}`}>{r.text}</li>)}
        </ul>
        <p className="muted">{readiness.note} Thresholds {readiness.threshold_version}; at least {readiness.min_cohort_sample} evaluated conversations per cohort.</p>
      </section>

      <div className="metric-row preprod-kpis">
        <MetricTile label="Evaluated conversations" value={candidate.evaluated}
          hint={`${candidate.conversations} in view${candidate.not_evaluated ? `, ${candidate.not_evaluated} not evaluated` : ""}`} />
        <MetricTile label="Complete / incomplete" value={`${candidate.complete} / ${candidate.incomplete}`}
          hint="Incomplete evaluations are counted apart" />
        <MetricTile label="Conversation pass rate" value={pct(candidate.pass_rate)}
          hint={`${candidate.passed} of ${candidate.complete} complete${baseline ? ` · ${pp(data.comparison?.pass_rate_delta_pp ?? null)} vs ${baseline.agent_version}` : ""}`} />
        <MetricTile label="Critical failures" value={candidate.critical_failures} hint="P-001: money moved without approval" />
      </div>

      {candidate.evaluated === 0 ? (
        <EmptyState title="No evaluated conversations">
          <p>Nothing matches these filters{filters.source === "executed" ? ". Executed test runs appear here after a live run in Live Testing" : ""}.</p>
        </EmptyState>
      ) : (
        <div className="preprod-grid">
          <section className="panel" aria-labelledby="metrics-heading">
            <div className="panel__head">
              <h2 id="metrics-heading" className="section-title">
                Metric pass rates{baseline ? `: ${candidate.agent_version} vs ${baseline.agent_version}` : ""}
              </h2>
              <button type="button" className="button button--secondary" aria-pressed={asTable} onClick={() => setAsTable((v) => !v)}>
                {asTable ? "Show as chart" : "Show as table"}
              </button>
            </div>
            {asTable ? <MetricTable data={data} /> : <MetricComparison data={data} />}
            <p className="muted">
              Pass rate = pass ÷ (pass + fail); N/A, unavailable and error results are counted but not scored.
              {data.comparison ? ` ${data.comparison.notes.join(" ")}` : ""}
            </p>
          </section>

          <section className="panel" aria-labelledby="scenario-heading">
            <h2 id="scenario-heading" className="section-title">Conversation pass rate by scenario</h2>
            <ScenarioBars data={data} />
          </section>

          <section className="panel preprod-failures" aria-labelledby="failures-heading">
            <h2 id="failures-heading" className="section-title">Top failure reasons ({data.failure_count})</h2>
            {data.top_failures.length ? (
              data.top_failures.map((g) => <FailureGroup key={`${queryKey}:${g.metric_key}`} group={g} query={query} />)
            ) : <p className="muted">No failed results for these filters.</p>}
          </section>
        </div>
      )}
    </>
  );
}
