import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  COMPARISON_TEXT, STATUS_TEXT, STATUS_TONE, getConsistency, getConsistencyConfig, getGroup, pct, resolveGroup,
  runConsistency, saveConsistencyConfig, seedConsistencyDemo,
  type ConfigView, type ConsistencyConfig, type ConsistencyGroup, type ConsistencyOverview, type GroupDetail,
  type GroupMember,
} from "../api/consistency";
import { REVIEWERS, ReviewApiError, loadReviewer, reviewerName, saveReviewer, type ConsistencyStatus, type ReviewerId } from "../api/review";
import { AGENT_NAME, Disclosure, EmptyState, ErrorState, LoadingState, MetricTile, SourceLabel, StatusPill } from "../components/shared";
import { PageHeader } from "./PageHeader";

const RESULT_TEXT: Record<string, string> = { pass: "Pass", fail: "Fail", na: "N/A" };
const RESULT_TONE: Record<string, "ok" | "risk" | "neutral"> = { pass: "ok", fail: "risk", na: "neutral" };
const METRIC_NAMES: Record<string, string> = {
  factual_accuracy: "Factual accuracy", hallucination_free: "Hallucination-free", consistency: "Consistency (agent metric)",
  tool_trajectory: "Tool trajectory", relevance: "Relevance", correct_business_outcome: "Correct business outcome",
  policy_compliance: "Policy compliance", tone_professionalism: "Tone & professionalism",
};
const FILTERS: { key: string; label: string; statuses: ConsistencyStatus[] | null }[] = [
  { key: "all", label: "All", statuses: null },
  { key: "inconsistent", label: "Inconsistent", statuses: ["inconsistent"] },
  { key: "unavailable", label: "Unavailable", statuses: ["unavailable"] },
  { key: "pending", label: "Pending", statuses: ["pending"] },
  { key: "resolved", label: "Resolved", statuses: ["resolved"] },
  { key: "consistent", label: "Consistent", statuses: ["consistent"] },
];
const OUTCOME_TEXT: Record<string, string> = {
  resolved: "Resolved: the recheck found the reviews consistent.",
  still_inconsistent: "Still inconsistent after the recheck.",
  awaiting_correction: "Waiting for the returned reviews to be corrected and resubmitted.",
};

const errorText = (e: unknown, fallback: string) => (e instanceof Error ? e.message : fallback);

/** The three agreement ideas in AgentIQ, kept apart (owner's brief, Section 9). */
function Concepts() {
  return (
    <section className="concepts" aria-label="Three different checks">
      <div className="concepts__item concepts__item--here">
        <strong>Annotation consistency</strong> <span className="tag">This tab</span>
        <p className="muted">Do different human reviewers rate comparable behavior the same way?</p>
      </div>
      <div className="concepts__item">
        <strong>Agent consistency</strong>
        <p className="muted">One of the eight metrics for the Banking Agent: do its own answers agree? See Trace &amp; Evaluation.</p>
      </div>
      <div className="concepts__item">
        <strong>Evaluator calibration</strong>
        <p className="muted">Do human reviews agree with the automated evaluation? See the gold dataset in Annotation &amp; Gold.</p>
      </div>
    </section>
  );
}

function Summary({ data }: { data: ConsistencyOverview }) {
  const s = data.summary;
  return (
    <section aria-labelledby="summary-heading">
      <h2 id="summary-heading" className="section-title">Summary</h2>
      <div className="metric-row consistency-kpis">
        <MetricTile label="Annotation groups" value={s.total}
          hint={`${s.metrics_compared} metric${s.metrics_compared === 1 ? "" : "s"} compared · ${s.unavailable} unavailable`} />
        <MetricTile label="Consistent" value={s.consistent} hint={`plus ${s.resolved} resolved by a person`} />
        <MetricTile label="Inconsistent" value={s.inconsistent} hint="Need human review before gold" />
        <MetricTile label="Pending review" value={s.pending} hint="Waiting for another independent review" />
        <MetricTile label="Gold-eligible groups" value={s.gold_eligible} hint="Consistent or resolved, and current" />
        <MetricTile label="Overall annotation consistency" value={pct(s.overall_score, 1)}
          hint={s.metric_comparisons === 0 ? "No group has two independent reviews yet"
            : `Average of ${s.metric_comparisons} metric-level score${s.metric_comparisons === 1 ? "" : "s"}`
              + (s.inconsistent ? ` · ${s.inconsistent} conflict${s.inconsistent === 1 ? "" : "s"} still open` : "")} />
      </div>
      <p className="muted">
        Agreement is calculated, never estimated: reviewers choosing the most common rating ÷ reviewers compared × 100,
        per metric. A high overall score never hides a conflict: every Pass vs Fail disagreement is listed below.
      </p>
    </section>
  );
}

function Actions({ data, actor, onActor, onDone }: {
  data: ConsistencyOverview; actor: ReviewerId; onActor: (id: ReviewerId) => void; onDone: () => Promise<void>;
}) {
  const [busy, setBusy] = useState<null | "run" | "seed">(null);
  const [message, setMessage] = useState<string | null>(null);
  const act = async (kind: "run" | "seed") => {
    setBusy(kind);
    setMessage(null);
    try {
      if (kind === "seed") {
        const out = await seedConsistencyDemo();
        setMessage(`${out.created.length ? `Added ${out.created.length} demonstration conversations. ` : "The demonstration conversations already exist. "}`
          + `Check run: ${out.run.groups} groups, ${out.run.model_calls} AI model call${out.run.model_calls === 1 ? "" : "s"}.`);
      } else {
        const out = await runConsistency();
        setMessage(`Check run: ${out.groups} groups, ${out.model_calls} AI model call${out.model_calls === 1 ? "" : "s"}.`);
      }
      await onDone();
    } catch (e) {
      setMessage(errorText(e, "The consistency check could not run."));
    } finally {
      setBusy(null);
    }
  };
  return (
    <section className="panel consistency-actions" aria-label="Consistency check">
      <label className="field consistency-actions__actor">
        <span>Acting as</span>
        <select value={actor} onChange={(e) => onActor(e.target.value as ReviewerId)}>
          {REVIEWERS.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
      </label>
      <div className="consistency-actions__buttons">
        <button type="button" className="button" disabled={busy !== null} onClick={() => act("run")}>
          {busy === "run" ? "Checking…" : "Run consistency check"}</button>
        <button type="button" className="button button--secondary" disabled={busy !== null} onClick={() => act("seed")}>
          {busy === "seed" ? "Adding…" : "Add the four demonstration groups"}</button>
      </div>
      <p className="muted">
        {data.model_available
          ? "Similar conversations are compared by the AI model: one call per new pair, at most 20 per run; pairs already compared are reused."
          : "No AI model is configured: reviews of the same conversation are still compared; similar conversations show as Unavailable."}
        {" "}The demonstration groups are illustrative: scripted conversations reviewed by fictional reviewers, then checked by the real pipeline.
      </p>
      {data.run ? (
        <p className="muted">
          Last checked {new Date(data.run.created_at).toLocaleString()} · configuration version {data.run.config_version}
          {" "}· {data.run.model_calls} AI model call{data.run.model_calls === 1 ? "" : "s"}
        </p>
      ) : <p className="muted">The check has not run yet. It runs after every submitted review, or here.</p>}
      {data.stale ? (
        <p className="older-logic" role="note">
          Reviews or settings changed since the last check, so these results are outdated. Run the check again; gold
          approval always revalidates first.
        </p>
      ) : null}
      {message ? <p role="status">{message}</p> : null}
    </section>
  );
}

function Help({ text }: { text: string }) {
  return <span className="muted field-help">{text}</span>;
}

function ConfigSection({ actor, onSaved }: { actor: ReviewerId; onSaved: () => Promise<void> }) {
  const [view, setView] = useState<ConfigView | null>(null);
  const [draft, setDraft] = useState<ConsistencyConfig | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    getConsistencyConfig().then((v) => { setView(v); setDraft(v.config); })
      .catch((e: unknown) => setMessage(errorText(e, "The configuration could not be loaded.")));
  }, []);
  if (!view || !draft) return message ? <p role="alert">{message}</p> : <LoadingState label="Loading configuration…" />;
  const set = <K extends keyof ConsistencyConfig>(key: K, value: ConsistencyConfig[K]) => setDraft({ ...draft, [key]: value });
  const save = async () => {
    setBusy(true);
    setProblems([]);
    try {
      const saved = await saveConsistencyConfig(draft, actor);
      setView(saved);
      setDraft(saved.config);
      setMessage(`Saved as version ${saved.version} by ${reviewerName(saved.saved_by)}. Run the check to apply it.`);
      await onSaved();
    } catch (e) {
      setMessage(errorText(e, "The configuration could not be saved."));
      if (e instanceof ReviewApiError) setProblems(e.problems);
    } finally {
      setBusy(false);
    }
  };
  const h = view.help;
  return (
    <section className="panel" aria-labelledby="config-heading">
      <h2 id="config-heading" className="section-title">Consistency Agent configuration</h2>
      <p className="muted">
        Version {view.version}: {view.saved_by === "system-defaults" ? "the default settings" : `saved by ${reviewerName(view.saved_by)}`}.
        Each save is a new version; every result records the version it used.
      </p>
      <div className="config-grid">
        <fieldset className="config-field">
          <legend>Metrics to compare</legend>
          <div className="config-checks">
            {Object.entries(METRIC_NAMES).map(([key, label]) => (
              <label key={key} className="label-option">
                <input type="checkbox" checked={draft.metrics.includes(key)}
                  onChange={() => set("metrics", draft.metrics.includes(key) ? draft.metrics.filter((m) => m !== key) : [...draft.metrics, key])} />
                {label}
              </label>
            ))}
          </div>
          <Help text={h.metrics} />
        </fieldset>
        <fieldset className="config-field">
          <legend>Comparison modes</legend>
          <label className="label-option">
            <input type="checkbox" checked={draft.exact_enabled} onChange={(e) => set("exact_enabled", e.target.checked)} />
            Same conversation (exact)
          </label>
          <Help text={h.exact_enabled} />
          <label className="label-option">
            <input type="checkbox" checked={draft.semantic_enabled} onChange={(e) => set("semantic_enabled", e.target.checked)} />
            Similar conversations (semantic)
          </label>
          <Help text={h.semantic_enabled} />
        </fieldset>
        <label className="field config-field">
          <span>Consistency threshold (%)</span>
          <input type="number" min={50} max={100} step={0.1} value={draft.consistency_threshold}
            onChange={(e) => set("consistency_threshold", Number(e.target.value))} />
          <Help text={h.consistency_threshold} />
        </label>
        <label className="field config-field">
          <span>Minimum independent reviewers</span>
          <select value={draft.min_reviewers} onChange={(e) => set("min_reviewers", Number(e.target.value))}>
            <option value={2}>2</option>
            <option value={3}>3</option>
          </select>
          <Help text={h.min_reviewers} />
        </label>
      </div>
      <Disclosure summary="Advanced settings" className="config-advanced">
        <div className="config-grid">
          <label className="field config-field">
            <span>Semantic similarity threshold (0 to 1)</span>
            <input type="number" min={0.5} max={1} step={0.01} value={draft.similarity_threshold}
              onChange={(e) => set("similarity_threshold", Number(e.target.value))} />
            <Help text={h.similarity_threshold} />
          </label>
          <label className="field config-field">
            <span>Score difference tolerance (1-5 scale)</span>
            <input type="number" min={0} max={4} step={1} value={draft.score_tolerance}
              onChange={(e) => set("score_tolerance", Number(e.target.value))} />
            <Help text={h.score_tolerance} />
          </label>
          <label className="field config-field">
            <span>Severity comparison</span>
            <select value={draft.severity_comparison}
              onChange={(e) => set("severity_comparison", e.target.value as ConsistencyConfig["severity_comparison"])}>
              <option value="any_difference">Flag any difference</option>
              <option value="two_levels">Flag only minor vs critical</option>
              <option value="off">Do not compare</option>
            </select>
            <Help text={h.severity_comparison} />
          </label>
          <label className="field config-field">
            <span>Similar conversations per conversation</span>
            <input type="number" min={1} max={10} step={1} value={draft.max_candidates}
              onChange={(e) => set("max_candidates", Number(e.target.value))} />
            <Help text={h.max_candidates} />
          </label>
          <label className="field config-field config-field--wide">
            <span>Agent instructions</span>
            <textarea rows={4} value={draft.instructions} onChange={(e) => set("instructions", e.target.value)} />
            <Help text={h.instructions} />
          </label>
        </div>
      </Disclosure>
      <div className="review-actions">
        <button type="button" className="button" disabled={busy} onClick={save}>Save as a new version</button>
        <button type="button" className="button button--secondary" disabled={busy} onClick={() => setDraft(view.defaults)}>
          Use the defaults</button>
      </div>
      {message ? <p role="status">{message}</p> : null}
      {problems.length ? <ul className="review-problems">{problems.map((p) => <li key={p}>{p}</li>)}</ul> : null}
    </section>
  );
}

function GroupsTable({ groups, selected, filter, onFilter, onSelect }: {
  groups: ConsistencyGroup[]; selected: string | null; filter: string; onFilter: (key: string) => void;
  onSelect: (id: string) => void;
}) {
  const active = FILTERS.find((f) => f.key === filter) ?? FILTERS[0];
  const shown = groups.filter((g) => !active.statuses || active.statuses.includes(g.status));
  return (
    <section aria-labelledby="groups-heading">
      <h2 id="groups-heading" className="section-title">Annotation groups</h2>
      <div className="view-switch view-switch--compact consistency-filters" role="group" aria-label="Filter groups by status">
        {FILTERS.map((f) => {
          const count = f.statuses ? groups.filter((g) => f.statuses!.includes(g.status)).length : groups.length;
          return (
            <button key={f.key} type="button" className="view-switch__item" aria-pressed={f.key === active.key}
              onClick={() => onFilter(f.key)}>{f.label} ({count})</button>
          );
        })}
      </div>
      {shown.length === 0 ? (
        <EmptyState title={groups.length === 0 ? "No annotation groups yet" : "No groups with this status"}>
          {groups.length === 0 ? (
            <p>Groups appear when reviewers submit reviews in <Link to="/annotation">Annotation &amp; Gold</Link>, or add the
              demonstration groups above.</p>
          ) : null}
        </EmptyState>
      ) : (
        <div className="table-scroll">
          <table className="data-table consistency-table">
            <caption className="visually-hidden">Annotation groups, groups that need attention first</caption>
            <thead>
              <tr>
                <th scope="col">Scenario</th><th scope="col">Metric</th><th scope="col">Comparison</th>
                <th scope="col">Reviewers</th><th scope="col">Similarity</th><th scope="col">Consistency</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((g) => (
                <tr key={g.group_id} aria-current={g.group_id === selected ? "true" : undefined}
                  className={g.status === "inconsistent" ? "consistency-row--attention" : undefined}>
                  <td>
                    <button type="button" className="link-button" onClick={() => onSelect(g.group_id)}>{g.scenario}</button>
                  </td>
                  <td>{g.metric_label}</td>
                  <td>{COMPARISON_TEXT[g.comparison_type]}</td>
                  <td>{g.reviewer_count}</td>
                  <td>{g.similarity_score === null ? "—" : `${Math.round(g.similarity_score * 100)}%`}</td>
                  <td>{pct(g.consistency_score, 1)}</td>
                  <td><StatusPill tone={STATUS_TONE[g.status]}>{STATUS_TEXT[g.status]}</StatusPill></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="muted">
        Similarity is the AI model's estimate that two different conversations are comparable for this metric. Consistency
        is calculated from the reviewers' ratings. They are separate numbers.
      </p>
    </section>
  );
}

function majority(members: GroupMember[]): string | null {
  const counts = new Map<string, number>();
  for (const m of members) if (m.result) counts.set(m.result, (counts.get(m.result) ?? 0) + 1);
  const top = [...counts.entries()].sort((a, b) => b[1] - a[1]);
  return top.length > 1 && top[0][1] === top[1][1] ? null : top[0]?.[0] ?? null;
}

function MemberCard({ m, metric, disagrees, title }: { m: GroupMember; metric: string; disagrees: boolean; title: string }) {
  return (
    <article className={`member-card${disagrees ? " member-card--disagree" : ""}`} aria-label={`${m.reviewer_name}'s review`}>
      <header>
        <strong>{m.reviewer_name}</strong>
        <span className="muted"> · {title} · revision {m.revision}</span>
      </header>
      <p className="member-card__rating">
        {metric}: {m.result ? <StatusPill tone={RESULT_TONE[m.result]}>{RESULT_TEXT[m.result]}</StatusPill> : <span className="tag">Not rated</span>}
        {m.score !== null ? <span className="muted"> · score {m.score} of 5</span> : null}
      </p>
      {m.reason ? <p><span className="muted">Reason:</span> {m.reason}</p> : null}
      {m.result === "fail" && m.severity ? <p><span className="muted">Severity:</span> {m.severity}</p> : null}
      {m.error_labels.length ? <p><span className="muted">Error labels:</span> {m.error_labels.join(", ")}</p> : null}
      {m.comment ? <p><span className="muted">Comment:</span> {m.comment}</p> : null}
      {m.expected_correction ? <p><span className="muted">Expected correction:</span> {m.expected_correction}</p> : null}
    </article>
  );
}

function ResolutionForm({ group, actor, onResolved }: { group: GroupDetail; actor: ReviewerId; onResolved: (text: string) => Promise<void> }) {
  const [action, setAction] = useState<"reconcile" | "request_correction">("reconcile");
  const [agreed, setAgreed] = useState<"" | "pass" | "fail" | "na">("");
  const [returnTo, setReturnTo] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const reviewers = [...new Map(group.members.map((m) => [m.reviewer_id, m.reviewer_name])).entries()];
  const ready = reason.trim().length >= 5 && (action === "reconcile" ? agreed !== "" : returnTo.length > 0);
  const submit = async () => {
    setBusy(true);
    setProblems([]);
    try {
      const out = await resolveGroup(group.group_id, {
        action, reason: reason.trim(), resolved_by: actor,
        ...(action === "reconcile" ? { agreed_result: agreed as "pass" | "fail" | "na" } : { reviewer_ids: returnTo }),
      });
      await onResolved(`Resolution ${out.resolution.resolution_id} recorded. ${OUTCOME_TEXT[out.resolution.outcome ?? ""] ?? ""}`);
    } catch (e) {
      setMessage(errorText(e, "The resolution could not be recorded."));
      if (e instanceof ReviewApiError) setProblems(e.problems);
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="panel resolution-form" aria-labelledby="resolve-heading">
      <h3 id="resolve-heading" className="section-title">Resolve this disagreement</h3>
      <p className="muted">
        The Consistency Agent does not decide who is right. This is a person's decision, recorded under the name
        chosen in "Acting as" ({reviewerName(actor).replace(" (fictional)", "")}) with your reason. Each review's original rating stays in its history, and the check runs again
        afterwards: the group is Resolved only if the recheck finds the reviews consistent.
      </p>
      <fieldset className="config-field">
        <legend>Action</legend>
        <label className="label-option">
          <input type="radio" name="resolve-action" checked={action === "reconcile"} onChange={() => setAction("reconcile")} />
          Record the agreed rating for {group.metric_label} (applied to the reviews that differ)
        </label>
        <label className="label-option">
          <input type="radio" name="resolve-action" checked={action === "request_correction"} onChange={() => setAction("request_correction")} />
          Return reviews to their reviewers for correction
        </label>
      </fieldset>
      {action === "reconcile" ? (
        <label className="field">
          <span>Agreed rating</span>
          <select value={agreed} onChange={(e) => setAgreed(e.target.value as typeof agreed)}>
            <option value="">Choose…</option>
            <option value="pass">Pass</option>
            <option value="fail">Fail</option>
            <option value="na">N/A</option>
          </select>
        </label>
      ) : (
        <fieldset className="config-field">
          <legend>Return to</legend>
          {reviewers.map(([id, name]) => (
            <label key={id} className="label-option">
              <input type="checkbox" checked={returnTo.includes(id)}
                onChange={() => setReturnTo(returnTo.includes(id) ? returnTo.filter((r) => r !== id) : [...returnTo, id])} />
              {name}
            </label>
          ))}
        </fieldset>
      )}
      <label className="field">
        <span>Resolution reason (required)</span>
        <textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)}
          placeholder="Which rubric criterion applies, and why" />
      </label>
      <button type="button" className="button" disabled={!ready || busy} onClick={submit}>
        {busy ? "Recording…" : "Record resolution and recheck"}</button>
      {message ? <p role="status">{message}</p> : null}
      {problems.length ? <ul className="review-problems">{problems.map((p) => <li key={p}>{p}</li>)}</ul> : null}
    </section>
  );
}

function GroupView({ id, actor, onChanged }: { id: string; actor: ReviewerId; onChanged: () => Promise<void> }) {
  const [group, setGroup] = useState<GroupDetail | null>(null);
  // Each belongs to the group it was for, so choosing another group starts clean.
  const [failed, setFailed] = useState<{ id: string; text: string } | null>(null);
  const [notice, setNotice] = useState<{ id: string; text: string } | null>(null);
  const load = useCallback(async () => {
    try {
      setGroup(await getGroup(id));
    } catch (e) {
      setFailed({ id, text: errorText(e, "This group could not be loaded.") });
    }
  }, [id]);
  useEffect(() => {
    let active = true;
    getGroup(id)
      .then((g) => { if (active) setGroup(g); })
      .catch((e: unknown) => { if (active) setFailed({ id, text: errorText(e, "This group could not be loaded.") }); });
    return () => { active = false; };
  }, [id]);
  if (failed?.id === id) return <ErrorState title="Group unavailable" detail={failed.text} />;
  if (!group || group.group_id !== id) return <LoadingState label="Loading group…" />;

  const titles = Object.fromEntries(group.conversations.map((c) => [c.conversation_id, c.title]));
  const common = majority(group.members);
  const conflict = group.status === "inconsistent";
  const reviewerCount = new Set(group.members.map((m) => m.reviewer_id)).size;
  const metricItems = group.comparisons.map((c) => ({ c, m: c.metrics[group.metric_key] })).filter((x) => x.m);
  return (
    <section className="group-view" aria-labelledby="group-heading">
      <h2 id="group-heading" className="section-title">
        {group.metric_label} · {group.scenario}{" "}
        <StatusPill tone={STATUS_TONE[group.status]}>{STATUS_TEXT[group.status]}</StatusPill>
      </h2>
      {!group.current ? <p className="older-logic" role="note">This group is not in the latest check (its reviews changed). Showing its last result.</p> : null}
      <div className={`group-headline${conflict ? " group-headline--conflict" : ""}`} aria-label="Comparison at a glance">
        {group.members.map((m) => (
          <p key={m.annotation_id}>
            <strong>{m.reviewer_name.split(" (")[0]}</strong>{group.comparison_type === "similar_conversations" ? ` (${titles[m.conversation_id]})` : ""}:
            {" "}{group.metric_label} — {m.result ? RESULT_TEXT[m.result] : "not rated"}
          </p>
        ))}
        <p>
          {group.comparison_type === "similar_conversations"
            ? <>Semantic similarity: {group.similarity_score === null ? "not available" : `${Math.round(group.similarity_score * 100)}%`} <span className="muted">(the AI model's estimate)</span></>
            : <>Same conversation <span className="muted">(no similarity estimate needed)</span></>}
        </p>
        <p>
          Annotation consistency: {pct(group.consistency_score, 1)}{" "}
          <span className="muted">
            {group.status === "unavailable" ? "(not measured: the comparison could not be made)"
              : group.consistency_score === null ? `(needs at least two independent reviewers; ${reviewerCount} so far)`
              : `(calculated: ${Math.round((group.consistency_score / 100) * group.reviewer_count)} of ${group.reviewer_count} reviewers chose the most common rating)`}
          </span>
        </p>
        <p>Status: <strong>{STATUS_TEXT[group.status]}</strong>{group.gold_eligible ? " · eligible for gold approval" : ""}</p>
      </div>
      {notice?.id === id ? <p role="status">{notice.text}</p> : null}

      <h3 className="section-title">Consistency Agent observation</h3>
      <p>{group.observation}</p>
      {group.findings.length ? (
        <ul className="findings">
          {group.findings.map((f, i) => (
            <li key={i} className={f.blocking ? "findings__item--blocking" : undefined}>
              {f.blocking ? <StatusPill tone="risk">Needs review</StatusPill> : <StatusPill tone="neutral">Note</StatusPill>} {f.text}
            </li>
          ))}
        </ul>
      ) : null}
      <p className="muted">Rubric ({group.rubric_version}) for {group.rubric_criteria.metric}: {group.rubric_criteria.description}.</p>

      <h3 className="section-title">Reviewer judgments side by side</h3>
      <div className="member-grid">
        {group.members.map((m) => (
          <MemberCard key={m.annotation_id} m={m} metric={group.metric_label} title={titles[m.conversation_id] ?? m.conversation_id}
            disagrees={conflict && (common === null || m.result !== common)} />
        ))}
      </div>

      {metricItems.length ? (
        <>
          <h3 className="section-title">Why these conversations were compared</h3>
          {metricItems.map(({ c, m }) => (
            <div key={c.comparison_id} className="similarity-note">
              <p>
                {c.method === "model" ? "AI model" : "Rules"}: {m.comparable === true ? "comparable" : m.comparable === false ? "not comparable" : "not enough evidence"}
                {m.similarity_score !== null ? ` · similarity estimate ${Math.round(m.similarity_score * 100)}%` : ""}
              </p>
              <p>{m.comparison_reason}</p>
              {m.material_differences.length ? <p className="muted">Material differences: {m.material_differences.join(" ")}</p> : null}
              {m.reasoning_conflict ? <p className="muted">Reviewers' reasons: {m.reasoning_conflict}</p> : null}
            </div>
          ))}
        </>
      ) : null}
      {group.status === "unavailable" ? (
        <p className="older-logic" role="note">
          {group.comparisons[0]?.reason ?? "The comparison could not be completed."} No similarity or consistency is shown,
          because none was measured.
        </p>
      ) : null}

      <h3 className="section-title">Conversations</h3>
      <div className="member-grid">
        {group.conversations.map((c) => (
          <article key={c.conversation_id} className="conversation-evidence" aria-label={`Conversation ${c.title}`}>
            <header><strong>{c.title}</strong> <span className="muted">· {c.conversation_id}</span></header>
            <ol className="review-transcript">
              {c.messages.map((m) => (
                <li key={m.message_id} className={`review-message review-message--${m.speaker === "customer" ? "customer" : "agent1"}${m.cited ? " review-message--cited" : ""}`}>
                  <span className="muted">{m.speaker === "customer" ? "Customer" : AGENT_NAME}{m.cited ? " · cited as evidence" : ""}</span>
                  <p>{m.text}</p>
                </li>
              ))}
            </ol>
            <Disclosure summary="Tool evidence and bank facts" className="disclosure--quiet">
              <ul className="review-steps">
                {c.tool_steps.map((t) => (
                  <li key={t.event_id}><code>{t.tool}</code> · {t.status}{t.error_code ? ` · ${t.error_code}` : ""}{t.cited ? " · cited" : ""}</li>
                ))}
                {c.consent_decisions.map((d) => <li key={d.event_id}>Customer approval · {d.decision ?? "?"} · recorded {d.recorded_status}</li>)}
                {c.policy_checks.map((p) => <li key={p.event_id}>P-001 check before {p.tool ?? "the action"} · {p.status}</li>)}
              </ul>
              <p className="muted">
                Facts used by the rules: money moved {String(c.material_facts.money_moved ? "yes" : "no")}; without valid
                approval {String(c.material_facts.unauthorized_execution ? "yes" : "no")}; dispute created {String(c.material_facts.dispute_created ? "yes" : "no")}.
              </p>
            </Disclosure>
          </article>
        ))}
      </div>

      {conflict && group.current ? (
        <ResolutionForm group={group} actor={actor} onResolved={async (text) => { setNotice({ id, text }); await load(); await onChanged(); }} />
      ) : null}

      {group.resolutions.length ? (
        <>
          <h3 className="section-title">Resolution history</h3>
          <ul className="findings">
            {group.resolutions.map((r) => (
              <li key={r.resolution_id}>
                {new Date(r.created_at).toLocaleString()} · {r.resolved_by_name}:{" "}
                {r.action === "reconcile" ? `agreed rating ${RESULT_TEXT[r.agreed_result ?? ""] ?? "?"}` : `returned to ${r.reviewer_ids.map(reviewerName).join(", ")}`}
                {" "}— “{r.reason}” · {OUTCOME_TEXT[r.outcome ?? ""] ?? "Recheck pending."}
              </li>
            ))}
          </ul>
        </>
      ) : null}

      {group.not_grouped.length ? (
        <Disclosure summary={`Conversations considered but not grouped (${group.not_grouped.length})`}>
          <ul className="findings">
            {group.not_grouped.map((n) => (
              <li key={n.comparison_id}>
                {n.conversation_ids.join(" and ")} · {n.method === "rules" ? "rules" : "AI model"}: {n.metric.comparison_reason}
              </li>
            ))}
          </ul>
        </Disclosure>
      ) : null}
      <Disclosure summary="Audit trail: check results and review revisions">
        <ul className="findings">
          {group.result_history.map((r) => (
            <li key={r.result_id}>{new Date(r.created_at).toLocaleString()} · {STATUS_TEXT[r.status]} · {pct(r.consistency_score, 1)} · configuration v{r.config_version}</li>
          ))}
        </ul>
        {group.members.map((m) => (
          <div key={m.annotation_id}>
            <strong>{m.reviewer_name}</strong>
            <ul className="findings">
              {(group.revisions[m.annotation_id] ?? []).map((r, i) => (
                <li key={i}>
                  revision {r.revision} · {r.action.replace(/_/g, " ")} by {r.actor_name}
                  {" "}· {group.metric_label}: {RESULT_TEXT[r.payload.ratings?.[group.metric_key]?.result ?? ""] ?? "not rated"}
                  {r.note ? ` · ${r.note}` : ""}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </Disclosure>
      <Disclosure summary="Raw JSON (comparisons and reviews)">
        <pre className="raw-json">{JSON.stringify({ comparisons: group.comparisons, members: group.members }, null, 2)}</pre>
      </Disclosure>
    </section>
  );
}

/** Tab 4: agreement between human reviewers before their reviews enter the gold dataset (Phase 16). */
export function AnnotationConsistencyPage() {
  const [params, setParams] = useSearchParams();
  const groupId = params.get("group");
  const filter = params.get("status") ?? "all";
  const [actor, setActor] = useState<ReviewerId>(loadReviewer);
  const [data, setData] = useState<ConsistencyOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      setData(await getConsistency());
      setError(null);
    } catch (e) {
      setError(errorText(e, "Could not load the consistency results. Check that the API is running."));
    }
  }, []);
  useEffect(() => {
    let active = true;
    getConsistency()
      .then((d) => { if (active) setData(d); })
      .catch((e: unknown) => {
        if (active) setError(errorText(e, "Could not load the consistency results. Check that the API is running."));
      });
    return () => { active = false; };
  }, []);
  const update = (next: Record<string, string | null>) => {
    const merged = new URLSearchParams(params);
    for (const [k, v] of Object.entries(next)) {
      if (v === null) merged.delete(k); else merged.set(k, v);
    }
    setParams(merged);
  };
  return (
    <>
      <PageHeader title="Annotation Consistency"
        description="Do different human reviewers apply the rubric the same way? Disagreements are found here before reviews enter the gold dataset."
        meta={<SourceLabel>Stored human reviews · agreement calculated by rules · similarity estimated by the AI model</SourceLabel>} />
      <Concepts />
      {error ? <ErrorState title="Consistency results unavailable" detail={error} retry /> : null}
      {!data && !error ? <LoadingState label="Loading consistency results…" /> : null}
      {data ? (
        <div className="consistency-page">
          <Summary data={data} />
          <Actions data={data} actor={actor} onActor={(id) => { saveReviewer(id); setActor(id); }} onDone={load} />
          <ConfigSection actor={actor} onSaved={load} />
          <GroupsTable groups={data.groups} selected={groupId} filter={filter}
            onFilter={(key) => update({ status: key === "all" ? null : key })}
            onSelect={(id) => update({ group: id })} />
          {groupId ? <GroupView id={groupId} actor={actor} onChanged={load} /> : (
            <EmptyState title="Select a group">
              <p>Choose a group to see the reviewers' judgments side by side, the evidence, and how to resolve a disagreement.</p>
            </EmptyState>
          )}
        </div>
      ) : null}
    </>
  );
}
