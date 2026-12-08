import { useEffect, useState, type KeyboardEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  getProduction,
  getProductionFailures,
  pct,
  pp,
  seedProduction,
  type Alert,
  type Band,
  type FailureItem,
  type ProductionDashboard,
  type ProductionQuery,
  type Segment,
  type SeriesPoint,
  type Severity,
} from "../api/analytics";
import { DataTable, EmptyState, ErrorState, FilterBar, InfoTip, LoadingState, MetricTile, SourceLabel, StatusPill, type Tone }
  from "../components/shared";
import { PageHeader } from "./PageHeader";
import { EvaluationVersionsNotice } from "../components/EvaluationVersions";
import { FailureRow } from "./PreproductionPage";
import { scenarioName } from "../api/labels";

const QUERY_KEYS = ["window", "date_from", "date_to", "metric", "version", "scenario", "cohort", "source"] as const;
type QueryKey = (typeof QUERY_KEYS)[number];

const LOADING_SOURCE = "Simulated production: illustrative seeded records with planned changes, not live traffic";

/** "2026-11-24" → "Nov 24", read as a calendar day (no time zone shift). */
export function shortDate(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
}

const SEVERITY: Record<Severity, { tone: Tone; icon: string; text: string }> = {
  critical: { tone: "risk", icon: "✕", text: "Critical" },
  serious: { tone: "risk", icon: "▼", text: "Serious" },
  warning: { tone: "warn", icon: "!", text: "Warning" },
  info: { tone: "neutral", icon: "i", text: "Info" },
};
const BAND: Record<Band, { tone: Tone; icon: string; text: string }> = {
  healthy: { tone: "ok", icon: "✓", text: "Healthy" },
  soft: { tone: "warn", icon: "!", text: "Soft breach" },
  hard: { tone: "risk", icon: "✕", text: "Hard breach" },
  no_data: { tone: "neutral", icon: "–", text: "No data" },
};

function Pill({ tone, icon, text }: { tone: Tone; icon: string; text: string }) {
  return <StatusPill tone={tone}><span aria-hidden="true">{icon}</span> {text}</StatusPill>;
}

// ---- Time series ---------------------------------------------------------------------------------------------------

const W = 960;
const H = 290;
const PAD = { left: 46, right: 104, top: 28, bottom: 58 };

function pointText(p: SeriesPoint, label: string): string {
  const r = p.rolling;
  const flags = [r.low_sample ? `low sample (under 20 scored)` : "", r.partial ? `only ${r.days} day${r.days === 1 ? "" : "s"} of data in the window` : "",
    p.critical ? `${p.critical} critical incident${p.critical === 1 ? "" : "s"}` : "",
    p.incomplete ? `${p.incomplete} evaluation${p.incomplete === 1 ? "" : "s"} incomplete` : "",
    p.unavailable ? `${p.unavailable} ${label} result${p.unavailable === 1 ? "" : "s"} not scored (judge unavailable)` : ""].filter(Boolean);
  return `${shortDate(p.date)}: ${label} 7-day rate ${pct(r.rate)} (${r.pass} of ${r.denominator} scored). That day: ` +
    `${p.conversations} conversations, ${p.pass} passed, ${p.fail} failed, ${p.not_scored} not scored` +
    `${flags.length ? `. ${flags.join("; ")}` : ""}.`;
}

function TimeSeries({ data }: { data: ProductionDashboard }) {
  const points = data.series;
  const [active, setActive] = useState<number | null>(null);
  const t = data.metric.threshold;
  const rates = points.map((p) => p.rolling.rate).filter((r): r is number => r !== null).map((r) => r * 100);
  const lo = Math.max(0, Math.min(80, ...rates.map((r) => Math.floor((r - 2) / 5) * 5), t.soft_min - 5));
  const x0 = PAD.left;
  const x1 = W - PAD.right;
  const y0 = PAD.top;
  const y1 = H - PAD.bottom;
  const step = (x1 - x0) / Math.max(1, points.length);
  const x = (i: number) => x0 + (i + 0.5) * step;
  const y = (v: number) => y1 - ((v - lo) / (100 - lo)) * (y1 - y0);
  const ticks = Array.from({ length: (100 - lo) / 5 + 1 }, (_, i) => lo + i * 5);
  const index = new Map(points.map((p, i) => [p.date, i]));
  const span = (from?: string, to?: string) => {
    const a = from ? index.get(from) : undefined;
    const b = to ? index.get(to) : undefined;
    return a === undefined || b === undefined ? null : { left: x0 + a * step, width: (b - a + 1) * step };
  };
  const base = span(data.baseline?.from, data.baseline?.to);
  const cur = span(data.current?.from, data.current?.to);

  // The line breaks where a day has no rate, so a gap is never drawn as data.
  const segments: string[] = [];
  let path = "";
  points.forEach((p, i) => {
    if (p.rolling.rate === null) {
      if (path) segments.push(path);
      path = "";
      return;
    }
    path += `${path ? "L" : "M"}${x(i).toFixed(1)},${y(p.rolling.rate * 100).toFixed(1)}`;
  });
  if (path) segments.push(path);

  const healthyY = y(t.healthy_min);
  const hardY = y(t.soft_min);
  const labelGap = Math.max(0, 13 - (hardY - healthyY));
  // Weekly ticks counted back from the last day, so the last label never collides with a neighbour.
  const xTicks = points.map((p, i) => ({ p, i })).filter(({ i }) => (points.length - 1 - i) % 7 === 0);

  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const last = points.length - 1;
    const next = e.key === "ArrowLeft" ? Math.max(0, (active ?? last) - 1)
      : e.key === "ArrowRight" ? Math.min(last, (active ?? last) + 1)
        : e.key === "Home" ? 0 : e.key === "End" ? last : null;
    if (next !== null) {
      e.preventDefault();
      setActive(next);
    }
  };
  const shown = active !== null ? points[active] : null;
  const tipLeft = active !== null ? (x(active) / W) * 100 : 0;
  const tipShift = tipLeft > 70 ? "-100%" : tipLeft < 30 ? "0%" : "-50%";

  const first = points.find((p) => p.rolling.rate !== null);
  const lastPoint = [...points].reverse().find((p) => p.rolling.rate !== null);
  const summary = first && lastPoint
    ? `${data.metric.label}, 7-day rolling pass rate from ${shortDate(points[0].date)} to ${shortDate(points[points.length - 1].date)}: ` +
      `${pct(first.rolling.rate)} at the start, ${pct(lastPoint.rolling.rate)} at the end. Healthy from ${t.healthy_min}%, hard breach below ${t.soft_min}%. ` +
      "Use the arrow keys to read each day, or show the table."
    : `${data.metric.label}: no scored results in this view.`;

  return (
    <div className="ts viz-root">
      <div className="viz-legend" aria-hidden="true">
        <span><span className="ts-key ts-key--line" /> 7-day rolling pass rate</span>
        <span><span className="ts-key ts-key--hollow" /> Under {data.thresholds.min_sample} scored results</span>
        <span><span className="viz-bound viz-bound--healthy" /> Healthy from {t.healthy_min}%</span>
        <span><span className="viz-bound viz-bound--hard" /> Hard breach below {t.soft_min}%</span>
        <span><span className="ts-event ts-event--critical">✕</span> Critical incident</span>
        <span><span className="ts-event">?</span> Incomplete evaluations</span>
      </div>
      <div className="ts-frame" tabIndex={0} role="group" aria-label={summary} onKeyDown={onKey}
        onFocus={() => setActive((a) => a ?? points.length - 1)} onBlur={() => setActive(null)} onMouseLeave={() => setActive(null)}>
        <svg viewBox={`0 0 ${W} ${H}`} className="ts-svg" aria-hidden="true">
          {base ? <rect className="ts-window ts-window--baseline" x={base.left} y={y0} width={base.width} height={y1 - y0} /> : null}
          {cur ? <rect className="ts-window ts-window--current" x={cur.left} y={y0} width={cur.width} height={y1 - y0} /> : null}
          {base ? <text className="ts-window-label" x={base.left + 4} y={y0 - 8}>Baseline</text> : null}
          {cur ? <text className="ts-window-label" x={cur.left + 4} y={y0 - 8}>
            {data.filters.window === "all" ? `All days (${data.current?.days})` : `Current (${data.current?.days} days)`}</text> : null}
          {ticks.map((v) => (
            <g key={v}>
              <line className="ts-grid" x1={x0} x2={x1} y1={y(v)} y2={y(v)} />
              <text className="ts-axis" x={x0 - 6} y={y(v) + 4} textAnchor="end">{v}%</text>
            </g>
          ))}
          <line className="ts-bound ts-bound--healthy" x1={x0} x2={x1} y1={healthyY} y2={healthyY} />
          <line className="ts-bound ts-bound--hard" x1={x0} x2={x1} y1={hardY} y2={hardY} />
          <text className="ts-bound-label" x={x1 + 6} y={healthyY + 4 - labelGap / 2}>Healthy {t.healthy_min}%</text>
          <text className="ts-bound-label" x={x1 + 6} y={hardY + 4 + labelGap / 2}>Hard limit {t.soft_min}%</text>
          {segments.map((d) => <path key={d} className="ts-line" d={d} />)}
          {points.map((p, i) => (p.rolling.rate !== null && p.rolling.low_sample ? (
            <circle key={p.date} className="ts-hollow" cx={x(i)} cy={y(p.rolling.rate * 100)} r={4.5} />
          ) : null))}
          {points.map((p, i) => (p.critical ? (
            <text key={`c${p.date}`} className="ts-event-mark ts-event-mark--critical" x={x(i)} y={y1 + 17} textAnchor="middle">✕</text>
          ) : p.unavailable || p.incomplete ? (
            <text key={`u${p.date}`} className="ts-event-mark" x={x(i)} y={y1 + 17} textAnchor="middle">?</text>
          ) : null))}
          {xTicks.map(({ p, i }) => (
            <text key={p.date} className="ts-axis" x={x(i)} y={y1 + 38} textAnchor="middle">{shortDate(p.date)}</text>
          ))}
          {active !== null && shown ? (
            <g>
              <line className="ts-cross" x1={x(active)} x2={x(active)} y1={y0} y2={y1} />
              {shown.rolling.rate !== null ? <circle className="ts-active" cx={x(active)} cy={y(shown.rolling.rate * 100)} r={5.5} /> : null}
            </g>
          ) : null}
          {points.map((p, i) => (
            <rect key={`h${p.date}`} className="ts-hit" x={x0 + i * step} y={y0} width={step} height={y1 - y0 + 24}
              onMouseEnter={() => setActive(i)} />
          ))}
        </svg>
        {shown ? (
          <div className="ts-tip" style={{ left: `${tipLeft}%`, transform: `translateX(${tipShift})` }}>
            <strong>{shortDate(shown.date)}</strong>
            <span>7-day rate: {pct(shown.rolling.rate)} ({shown.rolling.pass} of {shown.rolling.denominator} scored{shown.rolling.partial ? `, ${shown.rolling.days} days` : ""})</span>
            <span>That day: {shown.conversations} conversations · {shown.pass} passed · {shown.fail} failed · {shown.not_scored} not scored</span>
            {shown.rolling.low_sample ? <span>Low sample: under {data.thresholds.min_sample} scored results</span> : null}
            {shown.critical ? <span className="ts-tip__risk">✕ {shown.critical} critical incident{shown.critical === 1 ? "" : "s"}</span> : null}
            {shown.incomplete ? <span>{shown.incomplete} evaluation{shown.incomplete === 1 ? "" : "s"} incomplete that day</span> : null}
            {shown.unavailable ? <span>{shown.unavailable} {data.metric.label} result{shown.unavailable === 1 ? "" : "s"} not scored: judge unavailable</span> : null}
          </div>
        ) : null}
      </div>
      <p className="visually-hidden" aria-live="polite">{shown ? pointText(shown, data.metric.label) : ""}</p>
    </div>
  );
}

function SeriesTable({ data }: { data: ProductionDashboard }) {
  return (
    <DataTable caption={`${data.metric.label}: daily counts and the 7-day rolling pass rate`} rowKey={(p) => p.date}
      rows={data.series} columns={[
        { key: "date", header: "Date", render: (p) => p.date },
        { key: "conv", header: "Conversations", render: (p) => p.conversations },
        { key: "day", header: "Passed / failed / not scored", render: (p) => `${p.pass} / ${p.fail} / ${p.not_scored}` },
        { key: "rate", header: "7-day rate", render: (p) => `${pct(p.rolling.rate)} (${p.rolling.pass} of ${p.rolling.denominator})` },
        { key: "band", header: "Status", render: (p) => (p.rolling.low_sample ? "Low sample" : BAND[p.rolling.band].text) },
        { key: "events", header: "Events", render: (p) => [p.critical ? `${p.critical} critical` : "", p.incomplete ? `${p.incomplete} incomplete` : "",
          p.unavailable ? `${p.unavailable} not scored` : ""].filter(Boolean).join(", ") || "—" },
      ]} />
  );
}

// ---- Within-cohort comparison --------------------------------------------------------------------------------------

function SegmentComparison({ data }: { data: ProductionDashboard }) {
  const segs = data.breakdown;
  const rates = segs.flatMap((s) => [s.baseline.rate, s.current.rate]).filter((r): r is number => r !== null).map((r) => r * 100);
  const lo = Math.max(0, Math.min(60, ...rates.map((r) => Math.floor((r - 2) / 10) * 10)));
  const x = (v: number) => `${((v - lo) / (100 - lo)) * 100}%`;
  const t = data.metric.threshold;
  const share = (s: Segment, which: "baseline" | "current") => {
    const w = data[which];
    if (!w) return null;
    return s.group === "cohort" ? w.cohort_share[s.key] ?? null : w.scenario_share[s.key] ?? null;
  };
  const row = (s: Segment) => (
    <li key={`${s.group}:${s.key}`} className="viz-row prod-seg" tabIndex={0}
      aria-label={`${s.label}: baseline ${pct(s.baseline.rate)} (${s.baseline.pass} of ${s.baseline.denominator}), current ${pct(s.current.rate)} (${s.current.pass} of ${s.current.denominator}), change ${pp(s.delta_pp)}${s.low_sample ? ", low sample" : ""}`}>
      <span className="viz-row__label">{s.label}</span>
      <span className="viz-track">
        <span className="viz-bound viz-bound--healthy" style={{ left: x(t.healthy_min) }} />
        <span className="viz-bound viz-bound--hard" style={{ left: x(t.soft_min) }} />
        {s.baseline.rate !== null ? <span className="viz-dot viz-dot--baseline viz-dot--plot" style={{ left: x(s.baseline.rate * 100) }} /> : null}
        {s.current.rate !== null ? <span className="viz-dot viz-dot--candidate viz-dot--plot" style={{ left: x(s.current.rate * 100) }} /> : null}
      </span>
      <span className="viz-row__values prod-seg__values">
        <span><span className="muted">{pct(s.baseline.rate)} →</span> <strong>{pct(s.current.rate)}</strong></span>
        <span className="prod-seg__delta">
          {pp(s.delta_pp)} · {s.low_sample ? <span className="prod-seg__low"><span aria-hidden="true">?</span> low sample</span> : `n ${s.current.denominator}`}
        </span>
      </span>
      <span className="viz-tip" role="tooltip">
        <strong>{s.label}</strong>
        <span>Baseline: {pct(s.baseline.rate)}, {s.baseline.pass} of {s.baseline.denominator} passed; {pct(share(s, "baseline"))} of conversations.</span>
        <span>Current: {pct(s.current.rate)}, {s.current.pass} of {s.current.denominator} passed; {pct(share(s, "current"))} of conversations.</span>
        {s.low_sample ? <span>Fewer than {data.thresholds.min_sample} scored results in a window: read with care.</span> : null}
      </span>
    </li>
  );
  const cohorts = segs.filter((s) => s.group === "cohort");
  const scenarios = segs.filter((s) => s.group === "scenario");
  return (
    <div className="viz-root">
      <div className="viz-legend" aria-hidden="true">
        <span><span className="viz-dot viz-dot--baseline" /> Baseline</span>
        <span><span className="viz-dot viz-dot--candidate" /> Current</span>
        <span><span className="viz-bound viz-bound--healthy" /> Healthy from {t.healthy_min}%</span>
        <span><span className="viz-bound viz-bound--hard" /> Hard below {t.soft_min}%</span>
      </div>
      <h3 className="prod-subhead">By customer cohort</h3>
      <ul className="viz-rows prod-segs" aria-label={`${data.metric.label} by cohort, baseline and current`}>{cohorts.map(row)}</ul>
      <h3 className="prod-subhead">By scenario</h3>
      <ul className="viz-rows prod-segs" aria-label={`${data.metric.label} by scenario, baseline and current`}>{scenarios.map(row)}</ul>
      <div className="viz-axis prod-segs-axis" aria-hidden="true">
        <span />
        <span className="viz-axis__track">
          {Array.from({ length: (100 - lo) / 10 + 1 }, (_, i) => lo + i * 10).map((v) => <span key={v} style={{ left: x(v) }}>{v}%</span>)}
        </span>
      </div>
    </div>
  );
}

// ---- Alerts --------------------------------------------------------------------------------------------------------

function AlertItem({ alert, query, selectedMetric, onPlot }: {
  alert: Alert; query: ProductionQuery; selectedMetric: string; onPlot: (metric: string) => void;
}) {
  const [items, setItems] = useState<FailureItem[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const s = SEVERITY[alert.severity];
  const drill = alert.drill;
  const open = async () => {
    if (!drill) return;
    setLoading(true);
    try {
      setItems((await getProductionFailures({ ...query, metric: drill.metric, ...(drill.critical ? { critical: "true" } : {}) })).failures);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };
  return (
    <li className={`alert-item alert-item--${alert.severity}`}>
      <div className="alert-item__head">
        <Pill tone={s.tone} icon={s.icon} text={s.text} />
        <strong>{alert.title}</strong>
        {alert.since ? <span className="muted">since {shortDate(alert.since)}</span> : null}
      </div>
      <p>{alert.summary}</p>
      {alert.when ? <p><span className="alert-item__label">When:</span> {alert.when}</p> : null}
      {alert.affected ? <p><span className="alert-item__label">Where:</span> {alert.affected}</p> : null}
      <details className="alert-item__actions" open={alert.severity !== "info"}>
        <summary>Next steps</summary>
        <ul>{alert.actions.map((a) => <li key={a}>{a}</li>)}</ul>
      </details>
      <div className="alert-item__buttons">
        {alert.conversation_id ? (
          <>
            <Link to={`/trace-evaluation?conversation=${encodeURIComponent(alert.conversation_id)}`}>Open trace and evaluation</Link>
            {" · "}
            <Link to={`/annotation?case=${encodeURIComponent(alert.conversation_id)}`}>Review in Annotation</Link>
          </>
        ) : null}
        {drill && !alert.conversation_id && items === null ? (
          <button type="button" className="button button--secondary" onClick={open} disabled={loading}>
            {loading ? "Loading…" : "Show the failures"}
          </button>
        ) : null}
        {alert.kind === "threshold" && alert.metric_key && alert.metric_key !== selectedMetric ? (
          <button type="button" className="button button--secondary" onClick={() => onPlot(alert.metric_key as string)}>
            Plot this metric
          </button>
        ) : null}
      </div>
      {error ? <p role="alert" className="form-error">{error}</p> : null}
      {items ? (
        <ul className="failure-list" aria-label={`Failures behind: ${alert.title}`}>
          {items.map((f) => <FailureRow key={f.evaluation_id + f.metric_key} item={f} />)}
        </ul>
      ) : null}
    </li>
  );
}

/** B: all eight metrics at a glance, current against baseline, with the change in points and the status. */
function MetricHealth({ data, onPlot }: { data: ProductionDashboard; onPlot: (metric: string) => void }) {
  const current = data.current?.metrics ?? [];
  const base = new Map((data.baseline?.metrics ?? []).map((m) => [m.metric_key, m]));
  const delta = (a: number | null, b: number | null | undefined) =>
    a === null || b === null || b === undefined ? null : Math.round((a - b) * 1000) / 10;
  return (
    <DataTable caption="Metric health: current window against the baseline" rowKey={(m) => m.metric_key} rows={current}
      columns={[
        { key: "metric", header: "Metric", render: (m) => (
          <span className={m.metric_key === data.filters.metric ? "metric-health__selected" : undefined}>{m.label}</span>) },
        { key: "current", header: "Current", render: (m) => (
          <>{pct(m.rate)} <span className="muted">({m.pass} of {m.denominator}){m.low_sample ? " · low sample" : ""}</span></>) },
        { key: "baseline", header: "Baseline", render: (m) => { const b = base.get(m.metric_key); return b ? `${pct(b.rate)}` : "—"; } },
        { key: "change", header: "Change", render: (m) => pp(delta(m.rate, base.get(m.metric_key)?.rate)) },
        { key: "status", header: "Status", render: (m) => { const b = BAND[m.band]; return <Pill tone={b.tone} icon={b.icon} text={b.text} />; } },
        { key: "plot", header: "", render: (m) => (m.metric_key === data.filters.metric ? <span className="muted">Plotted</span> : (
          <button type="button" className="link-button" onClick={() => onPlot(m.metric_key)}>Plot<span className="visually-hidden"> {m.label}</span></button>)) },
      ]} />
  );
}

const INSIGHT_TAG: Record<string, string> = {
  observed: "Observed change", concentration: "Where failures sit", mix: "Customer mix", within: "Within a cohort",
  caution: "Caution",
};

/** F: findings computed by fixed rules from this page's numbers. They describe; they do not diagnose. */
function Insights({ items }: { items: NonNullable<ProductionDashboard["insights"]> }) {
  if (items.length === 0) {
    return <p className="muted">Nothing stands out: no metric with enough results is below its healthy level.</p>;
  }
  return (
    <ul className="insight-list">
      {items.map((i) => (
        <li key={i.text} className={`insight insight--${i.kind}`}>
          <span className="tag">{INSIGHT_TAG[i.kind] ?? i.kind}</span> {i.text}
        </li>
      ))}
    </ul>
  );
}

// ---- Page ----------------------------------------------------------------------------------------------------------

export function ProductionMonitoringPage() {
  const [params, setParams] = useSearchParams();
  const [seeded, setSeeded] = useState(false);
  const [data, setData] = useState<ProductionDashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [asTable, setAsTable] = useState(false);
  const [reloads, setReloads] = useState(0);
  const query: ProductionQuery = {};
  for (const key of QUERY_KEYS) {
    const value = params.get(key);
    if (value !== null) query[key] = value;
  }
  const queryKey = JSON.stringify(query);

  useEffect(() => {
    let active = true;
    seedProduction().then(() => { if (active) setSeeded(true); })
      .catch(() => { if (active) setError("The simulated production dataset could not be prepared. Check that the API is running."); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!seeded) return;
    let active = true;
    getProduction(JSON.parse(queryKey) as ProductionQuery)
      .then((d) => { if (active) { setData(d); setError(null); } })
      .catch((e: Error) => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [seeded, queryKey, reloads]);

  const setFilter = (key: QueryKey, value: string | null) => setParams((current) => {
    const next = new URLSearchParams(current);
    if (value === null) next.delete(key);
    else next.set(key, value);
    return next;
  });
  // A custom range starts from the window on screen, so it is valid at once; any other choice drops the dates.
  const setWindow = (value: string) => setParams((current) => {
    const next = new URLSearchParams(current);
    next.delete("date_from");
    next.delete("date_to");
    if (value === "7") next.delete("window");
    else next.set("window", value);
    if (value === "custom" && data?.current) {
      next.set("date_from", data.current.from);
      next.set("date_to", data.current.to);
    }
    return next;
  });

  const header = (
    <PageHeader title="Production Monitoring"
      description="Is quality holding up after release? A chosen window is compared with the first two weeks, metric by metric and cohort by cohort."
      meta={<SourceLabel>{data?.source_label.text ?? LOADING_SOURCE}</SourceLabel>} />
  );
  // A bad link (an unknown version or a malformed date in the URL) must not be a dead end: offer the way back.
  const badFilters = seeded && params.size > 0;
  if (error && !data) return (
    <>
      {header}
      <ErrorState title="Production Monitoring unavailable" detail={error} retry={!badFilters} />
      {badFilters ? (
        <p><button type="button" className="button button--secondary" onClick={() => setParams(new URLSearchParams())}>
          Reset filters</button></p>
      ) : null}
    </>
  );
  if (!data) return <>{header}<LoadingState label="Preparing the simulated production dataset (first visit only)…" /></>;

  const { filters, options, current, baseline, metric } = data;
  const drillQuery: ProductionQuery = { ...query };
  delete drillQuery.metric;
  const counts = data.alerts.reduce<Record<string, number>>((acc, a) => ({ ...acc, [a.severity]: (acc[a.severity] ?? 0) + 1 }), {});
  const raised = data.alert_counts?.open ?? data.alerts.filter((a) => a.severity !== "info").length;
  const openAlerts = data.alerts.filter((a) => a.severity !== "info");
  const notes = data.alerts.filter((a) => a.severity === "info");
  const noteIcon = { ok: "✓", warn: "!", info: "i" } as const;
  const range = data.data_range;
  // The window controls read the address, so a choice the API refuses (a start after the end) stays on screen with
  // its error instead of snapping back to the last good view.
  const windowChoice = options.windows.some((w) => w.value === query.window) ? query.window as string : filters.window;
  // How the current window is named on the tiles: "last 7 days", "all 30 days" or "Nov 24–Nov 30".
  const windowName = !current ? "" : filters.window === "all" ? `all ${current.days} days`
    : filters.window === "custom" ? `${shortDate(current.from)}–${shortDate(current.to)}` : `last ${current.days} days`;

  return (
    <>
      {header}

      <div className="preprod-filters-wrap prod-filters"><FilterBar label="Monitoring filters">
        <label className="field">Current window
          <select value={windowChoice} onChange={(e) => setWindow(e.target.value)}>
            {options.windows.map((w) => <option key={w.value} value={w.value}>{w.label}</option>)}
          </select>
        </label>
        {windowChoice === "custom" ? (
          <>
            <label className="field">From
              <input type="date" value={query.date_from ?? ""} min={range.from ?? undefined} max={range.to ?? undefined} required
                onChange={(e) => { if (e.target.value) setFilter("date_from", e.target.value); }} />
            </label>
            <label className="field">To
              <input type="date" value={query.date_to ?? ""} min={range.from ?? undefined} max={range.to ?? undefined} required
                onChange={(e) => { if (e.target.value) setFilter("date_to", e.target.value); }} />
            </label>
          </>
        ) : null}
        <label className="field">Metric
          <select value={filters.metric} onChange={(e) => setFilter("metric", e.target.value)}>
            {options.metrics.map((m) => <option key={m.metric_key} value={m.metric_key}>{m.label}</option>)}
          </select>
        </label>
        <label className="field">Agent version
          <select value={filters.agent_version ?? ""} onChange={(e) => setFilter("version", e.target.value || null)}>
            <option value="">All versions</option>
            {options.agent_versions.map((v) => <option key={v} value={v}>{v}</option>)}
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
        <label className="field">Provenance
          <select value={filters.source} onChange={(e) => setFilter("source", e.target.value === "seeded" ? null : e.target.value)}>
            <option value="seeded">Illustrative seeded</option>
            <option value="executed">Executed runs</option>
            <option value="all">All provenance</option>
          </select>
        </label>
        <button type="button" className="button button--secondary" onClick={() => setParams(new URLSearchParams())}>Reset filters</button>
      </FilterBar>
      {current ? (
        <p className="prod-filters__summary" aria-label="Periods in view">
          {filters.window === "all" ? `All days: ${shortDate(current.from)}–${shortDate(current.to)}`
            : `Current ${shortDate(current.from)}–${shortDate(current.to)}${baseline ? ` · baseline ${shortDate(baseline.from)}–${shortDate(baseline.to)}` : ""}`}
          {` · ${metric.label}`}
        </p>
      ) : null}
      </div>
      {error ? <p role="alert" className="form-error">{error}</p> : null}
      <EvaluationVersionsNotice versions={data.evaluation_versions} onUpdated={() => setReloads((n) => n + 1)} />

      {!current ? (
        <EmptyState title="No simulated production records">
          <p>Nothing matches these filters{filters.source === "executed" ? ". Live Testing runs are pre-production, so none are labelled simulated production" : ""}.</p>
        </EmptyState>
      ) : (
        <>
          <section className="comparability" aria-labelledby="windows-heading">
            <h2 id="windows-heading" className="comparability__title">
              {filters.window === "all" ? (
                <>Overview of all days: {shortDate(current.from)}–{shortDate(current.to)} ({current.days} days, {current.conversations} conversations), no baseline comparison</>
              ) : (
                <>
                  Baseline {baseline ? `${shortDate(baseline.from)}–${shortDate(baseline.to)} (${baseline.days} days, ${baseline.conversations} conversations)` : "unavailable"}
                  {" vs current "}{shortDate(current.from)}–{shortDate(current.to)} ({current.days} days, {current.conversations} conversations)
                </>
              )}
            </h2>
            <ul className="comparability__notes">
              {data.comparability.notes.map((n) => (
                <li key={n.text} className={`note note--${n.level}`}><span aria-hidden="true" className="note__icon">{noteIcon[n.level]}</span> {n.text}</li>
              ))}
            </ul>
          </section>

          <div className="metric-row prod-kpis">
            <MetricTile label={`${metric.label}, ${windowName}`} value={pct(metric.current?.rate ?? null)}
              hint={`${metric.current?.pass ?? 0} of ${metric.current?.denominator ?? 0} · ${baseline ? `${pp(metric.delta_pp)} vs ${pct(metric.baseline?.rate ?? null)}` : "no baseline"} · ${BAND[metric.current?.band ?? "no_data"].text}`} />
            <MetricTile label="Conversation pass rate" value={pct(current.pass_rate)}
              hint={`${current.passed} of ${current.passed + current.failed} complete · ${baseline ? `${pp(data.pass_rate_delta_pp)} vs baseline` : "no baseline"} · ${current.incomplete} incomplete`} />
            <MetricTile label="Open alerts" value={raised}
              hint={(["critical", "serious", "warning"] as const).map((k) => `${counts[k] ?? 0} ${k}`).join(" · ")} />
            <MetricTile label="Critical incidents" value={current.critical_failures}
              hint="P-001: money moved without a valid approval" />
            <MetricTile label={`Conversations, ${windowName}`} value={current.conversations}
              hint={`${current.per_day} a day; ${baseline ? `baseline ${baseline.per_day} a day` : "no baseline"}`} />
          </div>

          <section className="panel prod-section" aria-labelledby="insights-heading">
            <h2 id="insights-heading" className="section-title">
              What the numbers show{" "}
              <InfoTip label="How these findings are made">
                Each finding is computed by fixed rules from the numbers on this page; no model writes them. A measured
                decline, a change in customer mix and a change within one cohort are told apart. None of them proves a
                cause, and none is a reason to roll back without investigation.
              </InfoTip>
            </h2>
            <Insights items={data.insights ?? []} />
          </section>

          <section className="panel prod-section" aria-labelledby="health-heading">
            <h2 id="health-heading" className="section-title">Metric health</h2>
            <div className="metric-health">
              <MetricHealth data={data} onPlot={(m) => setFilter("metric", m)} />
            </div>
          </section>

          <div className="preprod-grid">
            <section className="panel" aria-labelledby="series-heading">
              <div className="panel__head">
                <h2 id="series-heading" className="section-title">{metric.label}: 7-day rolling pass rate</h2>
                <button type="button" className="button button--secondary" aria-pressed={asTable} onClick={() => setAsTable((v) => !v)}>
                  {asTable ? "Show as chart" : "Show as table"}
                </button>
              </div>
              {asTable ? <SeriesTable data={data} /> : <TimeSeries data={data} />}
              <p className="muted">
                {metric.definition} Each point pools the last 7 days: pass ÷ (pass + fail); N/A and unavailable results are not scored.
              </p>
            </section>

            <section className="panel prod-alerts" aria-labelledby="alerts-heading">
              <h2 id="alerts-heading" className="section-title">Alerts and investigation ({data.alerts.length})</h2>
              {data.alerts.length ? (
                <>
                  <p className="muted alert-count-note">
                    {raised} open alert{raised === 1 ? "" : "s"} need{raised === 1 ? "s" : ""} action: critical incidents and
                    threshold breaches in the current window.
                    {notes.length ? ` ${notes.length} information note${notes.length === 1 ? "" : "s"} (evaluation coverage or small samples) ${notes.length === 1 ? "is" : "are"} listed apart and not counted.` : ""}
                    {" "}Breaches that recovered before this window are not alerts; the trend chart shows them.
                  </p>
                  {openAlerts.length ? (
                    <>
                      <h3 className="prod-subhead">Open: needs action</h3>
                      <ul className="alert-list" aria-label="Open alerts">
                        {openAlerts.map((a) => (
                          <AlertItem key={`${queryKey}:${a.id}`} alert={a} query={drillQuery} selectedMetric={filters.metric}
                            onPlot={(m) => setFilter("metric", m)} />
                        ))}
                      </ul>
                    </>
                  ) : null}
                  {notes.length ? (
                    <>
                      <h3 className="prod-subhead">Information</h3>
                      <ul className="alert-list" aria-label="Information notes">
                        {notes.map((a) => (
                          <AlertItem key={`${queryKey}:${a.id}`} alert={a} query={drillQuery} selectedMetric={filters.metric}
                            onPlot={(m) => setFilter("metric", m)} />
                        ))}
                      </ul>
                    </>
                  ) : null}
                </>
              ) : <p className="muted">No alerts: every metric with enough results is within its demo threshold, and there are no critical incidents.</p>}
              <p className="muted">{data.note} Thresholds {data.thresholds.version}.</p>
            </section>

            <section className="panel" aria-labelledby="segments-heading">
              <h2 id="segments-heading" className="section-title">
                {metric.label}: {baseline ? "baseline vs current, within each group" : "within each group (no baseline to compare)"}
              </h2>
              <SegmentComparison data={data} />
              {metric.mix_adjusted_rate !== null && metric.current?.rate != null && metric.baseline?.rate != null ? (
                <p className="muted">
                  At the baseline's cohort mix, the current rate would be {pct(metric.mix_adjusted_rate)} (actual {pct(metric.current.rate)},
                  baseline {pct(metric.baseline.rate)}). The gap to the actual rate reflects the change in mix; the rest is a change within cohorts.
                </p>
              ) : null}
            </section>
          </div>
        </>
      )}
    </>
  );
}
