import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { getTestAgent, listTestAgents, type ConfigDetail, type ConfigSummary } from "../api/testAgents";
import {
  RunApiError,
  STOP_REASON_TEXT,
  getBatch,
  getRun,
  getRunOptions,
  listBatches,
  runEventsUrl,
  startRuns,
  stopBatch,
  stopRun,
  type RunEvent,
  type RunMode,
  type RunOptions,
  type TestBatch,
  type TestRun,
} from "../api/testRuns";
import { ChatBubble, EmptyState, ErrorState, LoadingState, SourceLabel, StatusPill, type Tone } from "../components/shared";
import { RevealText } from "../components/Reply";
import { PageHeader } from "./PageHeader";

const EVENT_TYPES: RunEvent["type"][] = ["run_started", "stage", "message", "tool_started", "tool_finished",
  "evaluation_started", "evaluation_finished", "run_terminal"];
const STATUS_TONE: Record<string, Tone> = { queued: "neutral", running: "warn", completed: "ok", stopped: "neutral", failed: "risk" };
const VERDICT_TONE: Record<string, Tone> = { PASS: "ok", FAIL: "risk", INCOMPLETE: "warn" };
const FINAL = ["completed", "stopped", "failed"];

const text = (value: unknown) => (typeof value === "string" ? value : "");
const seconds = (from: string | null, to: string | number | null) =>
  from ? Math.max(0, Math.round(((to ? new Date(to).getTime() : Date.now()) - new Date(from).getTime()) / 1000)) : 0;

function RunStatus({ run }: { run: TestRun }) {
  return <StatusPill tone={STATUS_TONE[run.status]}>{run.status === "running" && run.stop_requested ? "stopping" : run.status}</StatusPill>;
}

/** The live view of one run. Stored events are loaded first (so a refresh shows everything), then new ones stream. */
export type RunSummary = {
  status: string;
  stopText: string;
  errorCode: string | null;
  verdict: string | null;
  claim: string | null;
  conversationId: string | null;
};

function RunView({ runId, onFinished, onSummary }: { runId: string; onFinished: () => void; onSummary: (s: RunSummary | null) => void }) {
  const [run, setRun] = useState<TestRun | null>(null);
  const [events, setEvents] = useState<Map<number, RunEvent>>(new Map());
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [stopping, setStopping] = useState(false);
  // True when the run had already finished before this page opened it: what follows is a replay of the saved record,
  // not something happening now, and the page must say so.
  const [saved, setSaved] = useState(false);
  const [instant, setInstant] = useState(false); // "Show the whole conversation now": no pacing, no typing
  const end = useRef<HTMLDivElement>(null);
  const onFinishedRef = useRef(onFinished);
  useEffect(() => { onFinishedRef.current = onFinished; }, [onFinished]);
  const onSummaryRef = useRef(onSummary);
  useEffect(() => { onSummaryRef.current = onSummary; }, [onSummary]);

  useEffect(() => {
    let active = true;
    let source: EventSource | null = null;
    const add = (list: RunEvent[]) => setEvents((current) => {
      const next = new Map(current);
      for (const e of list) next.set(e.seq, e); // keyed by sequence number: a replayed event is not shown twice
      return next;
    });
    getRun(runId).then((loaded) => {
      if (!active) return;
      setRun(loaded);
      add(loaded.events ?? []);
      if (FINAL.includes(loaded.status)) { setSaved(true); return; }
      const last = Math.max(0, ...(loaded.events ?? []).map((e) => e.seq));
      source = new EventSource(runEventsUrl(runId, last));
      const handle = (message: MessageEvent<string>) => {
        const event = JSON.parse(message.data) as RunEvent;
        add([event]);
        if (event.type === "run_terminal") {
          source?.close();
          getRun(runId).then((final) => { if (active) setRun(final); }).catch(() => undefined);
          onFinishedRef.current();
        } else if (event.type === "run_started" || event.type === "message") {
          setRun((r) => (r && r.status === "queued" ? { ...r, status: "running", started_at: event.created_at } : r));
        }
      };
      for (const type of EVENT_TYPES) source.addEventListener(type, handle as EventListener);
    }).catch(() => { if (active) setError("This run could not be loaded."); });
    return () => { active = false; source?.close(); };
  }, [runId]);

  const running = run !== null && !FINAL.includes(run.status);
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [running]);

  const ordered = [...events.values()].sort((a, b) => a.seq - b.seq);
  // Messages and tool steps appear one at a time, like a chat, even when the run (or a stored run) has already
  // produced them all: each one waits a moment after the previous one is shown.
  const paced = ordered.filter((e) => e.type === "message" || e.type === "tool_finished");
  const [shown, setShown] = useState(0);
  const visible = paced.slice(0, shown);
  useEffect(() => {
    if (shown >= paced.length) return;
    const next = paced[shown];
    const wait = shown === 0 ? 300 : next.type === "message" ? 1000 : 500;
    const timer = setTimeout(() => setShown((n) => n + 1), wait);
    return () => clearTimeout(timer);
  }, [shown, paced]);
  // Keep the newest message in view by scrolling the log box only, never the page.
  useEffect(() => {
    const box = end.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [visible.length]);

  const finalEvent = ordered.find((e) => e.type === "run_terminal")?.data;
  const finalVerdict = ordered.find((e) => e.type === "evaluation_finished")?.data.verdict;
  const done = Boolean(finalEvent) && shown >= paced.length;
  const stopText = finalEvent ? STOP_REASON_TEXT[text(finalEvent.stop_reason)] ?? text(finalEvent.stop_reason) : "";
  const verdict = finalVerdict ? text(finalVerdict) : null;
  useEffect(() => {
    if (!done || !run) { onSummaryRef.current(null); return; }
    onSummaryRef.current({ status: run.status, stopText, errorCode: run.error_code ?? null, verdict,
      claim: run.customer_claim ?? null, conversationId: run.conversation_id ?? null });
  }, [done, run, stopText, verdict]);

  if (error) return <ErrorState title="Run unavailable" detail={error} />;
  if (!run) return <LoadingState label="Loading run…" />;

  const started = ordered.find((e) => e.type === "run_started")?.data ?? {};
  const terminal = ordered.find((e) => e.type === "run_terminal")?.data;
  const lastStage = [...ordered].reverse().find((e) => e.type === "stage");
  const turns = ordered.filter((e) => e.type === "message" && e.data.speaker === "customer" && e.data.delivered).length;
  const elapsed = seconds(run.started_at, FINAL.includes(run.status) ? run.finished_at : now);
  const offline = run.run_mode === "offline_fixture";
  const finishedDate = run.finished_at ? new Date(run.finished_at) : null;
  const finishedAt = finishedDate && !Number.isNaN(finishedDate.getTime())
    ? finishedDate.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })
    : null;
  const evaluating = ordered.some((e) => e.type === "evaluation_started");
  const evaluated = ordered.some((e) => e.type === "evaluation_finished");
  const talked = evaluating || Boolean(terminal);
  type StepState = "done" | "current" | "pending";
  const steps: { label: string; state: StepState }[] = [
    { label: `Conversation (${turns} ${turns === 1 ? "turn" : "turns"})`, state: talked ? "done" : running ? "current" : "pending" },
    { label: "Evaluation", state: evaluated ? "done" : evaluating && !terminal ? "current" : "pending" },
    { label: "Result", state: terminal ? "done" : "pending" },
  ];

  const stop = async () => {
    setStopping(true);
    try {
      setRun(await stopRun(run.id));
    } catch {
      setError("Stop could not be sent.");
    } finally {
      setStopping(false);
    }
  };

  return (
    <section className="agent-chat live-run" aria-labelledby="run-heading">
      <div className="live-run__head">
        <h2 id="run-heading" className="section-title">
          {text(started.config_name) || run.run_ref} · run {run.position}
        </h2>
        <RunStatus run={run} />
        {offline ? <SourceLabel>Offline replay: scripted messages, not a live conversation</SourceLabel> : null}
      </div>
      {saved ? (
        <div className="live-run__saved" role="note" aria-label="Saved run">
          <p>
            <strong>Saved run: nothing is running now.</strong> This run finished
            {finishedAt ? ` on ${finishedAt}` : " earlier"}; its conversation is replayed from the saved record. To test
            again, choose a test customer in Run setup and press Start run.
          </p>
          {shown < paced.length ? (
            <button type="button" className="button button--secondary button--small" onClick={() => { setInstant(true); setShown(paced.length); }}>
              Show the whole conversation now
            </button>
          ) : null}
        </div>
      ) : null}
      <p className="muted live-run__meta" aria-live="polite">
        {running ? (lastStage ? text(lastStage.data.label) : "Waiting to start") : saved && finishedAt ? `Finished ${finishedAt}` : "Finished"} · {turns} customer
        {turns === 1 ? " turn" : " turns"} · {elapsed}s elapsed · {run.run_ref}
      </p>
      <ol className="run-steps" aria-label="Run progress">
        {steps.map((step) => (
          <li key={step.label} className={`run-step run-step--${step.state}`} aria-current={step.state === "current" ? "step" : undefined}>
            <span className="run-step__mark" aria-hidden="true">{step.state === "done" ? "✓" : step.state === "current" ? "●" : "○"}</span>
            {step.label}
            <span className="visually-hidden">{step.state === "done" ? " (done)" : step.state === "current" ? " (in progress)" : " (not started)"}</span>
          </li>
        ))}
      </ol>
      {running ? (
        <button type="button" className="button" disabled={stopping || run.stop_requested} onClick={stop}>
          {run.stop_requested ? "Stopping…" : "Stop"}
        </button>
      ) : null}

      <div ref={end} className="transcript live-run__log" role="log" aria-label="Conversation">
        {visible.map((e) => {
          if (e.type === "message") {
            const delivered = e.data.delivered !== false;
            const fromCustomer = e.data.speaker === "customer";
            // Test customer on the right, banking assistant on the left, as in Banking Agent.
            return (
              <div key={e.id} className={`live-turn ${fromCustomer ? "live-turn--end" : "live-turn--start"}`}>
                <ChatBubble numbered actor={fromCustomer ? "agent2" : "agent1"}>
                  <RevealText text={text(e.data.text)} instant={instant} />
                  {!delivered ? <div className="muted">Not sent: {text(e.data.note)}</div> : null}
                </ChatBubble>
              </div>
            );
          }
          if (e.type === "tool_finished") {
            const ok = text(e.data.status) === "completed";
            return (
              <div key={e.id} className="live-run__tool">
                <span className="muted">Agent 1 used</span> <code>{text(e.data.tool_name)}</code>{" "}
                <StatusPill tone={ok ? "ok" : e.data.error_code ? "neutral" : "warn"}>
                  {ok ? "completed" : `${text(e.data.status)}${e.data.error_code ? `: ${text(e.data.error_code)}` : ""}`}
                </StatusPill>
              </div>
            );
          }
          return null;
        })}
        {running && !terminal ? (
          <div className="live-run__typing muted" aria-live="polite">Waiting for the next message…</div>
        ) : null}
      </div>
    </section>
  );
}

function BatchPanel({ batch, selectedRun, onSelect, onStop }: {
  batch: TestBatch;
  selectedRun: string | null;
  onSelect: (runId: string) => void;
  onStop: () => void;
}) {
  const open = batch.finished < batch.requested_runs;
  return (
    <section className="agent-side" aria-labelledby="batch-heading">
      <h2 id="batch-heading" className="section-title">Batch progress</h2>
      <p>
        <strong>{batch.finished} of {batch.requested_runs}</strong> finished · {batch.counts.running} running ·{" "}
        {batch.counts.queued} queued · {batch.concurrency} at a time
      </p>
      <progress max={batch.requested_runs} value={batch.finished} aria-label="Runs finished" />
      <p className="muted">
        {Object.entries(batch.verdicts).map(([v, n]) => `${v} ${n}`).join(" · ") || "No verdicts yet"}
      </p>
      <ul className="conversation-list">
        {batch.runs.map((r) => (
          <li key={r.id}>
            <button type="button" className="conversation-list__item" aria-current={selectedRun === r.id ? "true" : undefined}
              onClick={() => onSelect(r.id)}>
              <span>Run {r.position}</span>
              <span className="muted">
                <StatusPill tone={STATUS_TONE[r.status]}>{r.status}</StatusPill>
                {r.verdict ? ` · ${r.verdict}` : ""}{r.exchanges ? ` · ${r.exchanges} turns` : ""}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {open ? <button type="button" className="button" onClick={onStop}>Stop the whole batch</button> : null}
    </section>
  );
}

/** Tab 5: start agent-to-agent test runs and watch them live. */
export function LiveTestingPage() {
  const [params, setParams] = useSearchParams();
  const runId = params.get("run");
  const batchId = params.get("batch");
  const [options, setOptions] = useState<RunOptions | null>(null);
  const [configs, setConfigs] = useState<ConfigSummary[] | null>(null);
  const [recent, setRecent] = useState<TestBatch[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [configId, setConfigId] = useState(params.get("config") ?? "");
  const [detail, setDetail] = useState<ConfigDetail | null>(null);
  const [version, setVersion] = useState<number | null>(params.get("version") ? Number(params.get("version")) : null);
  const [mode, setMode] = useState<RunMode>("live_model");
  const [setupOpen, setSetupOpen] = useState(true);
  const [summary, setSummary] = useState<RunSummary | null>(null);
  const [runs, setRuns] = useState(1);
  const [batch, setBatch] = useState<TestBatch | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  /** Shows a run, keeping the other URL parameters, so a reload keeps the chosen test customer and version. */
  const show = (batch: string, run: string, used?: { config: string; version: number }) => setParams((current) => {
    const next = new URLSearchParams(current);
    next.set("batch", batch);
    next.set("run", run);
    if (used) {
      next.set("config", used.config);
      next.set("version", String(used.version));
    }
    return next;
  });

  const refreshLists = () => {
    getRunOptions().then(setOptions).catch(() => undefined);
    listBatches().then((b) => setRecent(b.batches)).catch(() => undefined);
  };

  // The selection the page was opened with; read once, by the first load below. setParams changes identity with the
  // address, so the first load reaches it through a ref instead of re-running.
  const openedWithBatch = useRef(batchId);
  const setParamsRef = useRef(setParams);
  useEffect(() => { setParamsRef.current = setParams; }, [setParams]);

  useEffect(() => {
    let active = true;
    Promise.all([getRunOptions(), listTestAgents(), listBatches()])
      .then(([o, c, b]) => {
        if (!active) return;
        setOptions(o);
        setConfigs(c.configs);
        setRecent(b.batches);
        if (!o.live_available) setMode("offline_fixture");
        // Opened with nothing selected (a new browser tab, a typed address) while a batch is still running: show that
        // batch rather than an empty page, so a run in progress never looks stopped (BUG-003).
        const live = openedWithBatch.current ? undefined : b.batches.find((x) => x.finished < x.requested_runs && x.runs.length);
        if (live) {
          const shown = live.runs.find((r) => r.status === "running") ?? live.runs.find((r) => r.status === "queued") ?? live.runs[0];
          setConfigId(live.config_id);
          setVersion(live.config_version);
          setParamsRef.current((current) => {
            const next = new URLSearchParams(current);
            next.set("batch", live.batch_id);
            next.set("run", shown.id);
            next.set("config", live.config_id);
            next.set("version", String(live.config_version));
            return next;
          }, { replace: true });
        } else {
          setConfigId((current) => current || c.configs[0]?.config_id || "");
        }
      })
      .catch(() => { if (active) setLoadError("Could not load Live Testing. Check that the API is running."); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!configId) return;
    let active = true;
    getTestAgent(configId).then((d) => {
      if (!active) return;
      setDetail(d);
      setRuns(d.config.runs);
      setVersion((v) => (v && d.versions.some((x) => x.version === v) ? v : d.version));
    }).catch(() => { if (active) setMessage("That test customer could not be loaded."); });
    return () => { active = false; };
  }, [configId]);

  // Keep the selected batch up to date while any of its runs is unfinished.
  useEffect(() => {
    if (!batchId) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = () => getBatch(batchId).then((b) => {
      if (!active) return;
      setBatch(b);
      if (b.finished < b.requested_runs) timer = setTimeout(poll, 1500);
    }).catch(() => undefined);
    poll();
    return () => { active = false; if (timer) clearTimeout(timer); };
  }, [batchId]);

  // The title shows in every state, so the page is never headless while it loads or after a failure.
  const description = "The test customer and the banking assistant talk to each other. Each run is saved, traced and evaluated.";
  if (loadError) return <><PageHeader title="Live Testing" description={description} /><ErrorState title="Live Testing unavailable" detail={loadError} retry /></>;
  if (!options || !configs) return <><PageHeader title="Live Testing" description={description} /><LoadingState label="Loading Live Testing…" /></>;

  const offlineAllowed = detail ? options.offline_scenarios.includes(detail.config.scenario_id) : false;
  const budget = options.budget;
  const start = async () => {
    if (!configId) return;
    setBusy(true);
    setMessage(null);
    try {
      const created = await startRuns({ config_id: configId, version: version ?? undefined, runs, run_mode: mode });
      setBatch(created);
      show(created.batch_id, created.runs[0].id, { config: created.config_id, version: created.config_version });
      refreshLists();
    } catch (e) {
      setMessage(e instanceof RunApiError ? e.message : "The run could not be started.");
    } finally {
      setBusy(false);
    }
  };

  const shownBatch = batch && batch.batch_id === batchId ? batch : null;

  return (
    <div className="agent-page live-page banking-chat">
      <PageHeader
        title="Live Testing"
        description={description}
      />
      <div className={`agent-layout live-layout${setupOpen ? "" : " agent-layout--collapsed"}`}>
        <section className="agent-setup" aria-labelledby="setup-heading">
          <button type="button" className="pane-toggle" aria-expanded={setupOpen}
            aria-label={setupOpen ? "Hide run setup" : "Show run setup"}
            onClick={() => setSetupOpen((open) => !open)}>
            <span aria-hidden="true">{setupOpen ? "‹" : "›"}</span>
          </button>
          <h2 id="setup-heading" className="section-title">Run setup</h2>
          {configs.length === 0 ? (
            <EmptyState title="No test customers yet">
              <p><Link to="/test-agent-studio">Create one in Test Agent Studio</Link> first.</p>
            </EmptyState>
          ) : (
            <form aria-label="Run setup" onSubmit={(e) => { e.preventDefault(); void start(); }}>
              <label className="field">
                Test customer
                <select value={configId} onChange={(e) => { setConfigId(e.target.value); setVersion(null); }}>
                  {configs.map((c) => <option key={c.config_id} value={c.config_id}>{c.name} (v{c.latest_version})</option>)}
                </select>
              </label>
              <label className="field">
                Version
                <select value={version ?? ""} onChange={(e) => setVersion(Number(e.target.value))} disabled={!detail}>
                  {(detail?.versions ?? []).map((v) => <option key={v.version} value={v.version}>v{v.version} · {v.name}</option>)}
                </select>
              </label>
              <fieldset className="rating-row live-modes">
                <legend>Mode</legend>
                <label className="studio-choice">
                  <input type="radio" name="mode" checked={mode === "live_model"} disabled={!options.live_available}
                    onChange={() => setMode("live_model")} />
                  <span>Live{options.live_available ? "" : " (not configured)"}</span>
                </label>
                <label className="studio-choice">
                  <input type="radio" name="mode" checked={mode === "offline_fixture"} disabled={!offlineAllowed}
                    onChange={() => setMode("offline_fixture")} />
                  <span>Offline replay, for development{offlineAllowed ? "" : " (card payment scenarios only)"}</span>
                </label>
              </fieldset>
              <label className="field">
                Number of runs (1–{budget.max_runs_per_batch})
                <input type="number" min={1} max={budget.max_runs_per_batch} value={runs}
                  onChange={(e) => setRuns(Number(e.target.value))} />
              </label>
              <p className="muted">
                Live runs left today: {budget.live_runs_left_today} of {budget.live_runs_per_day} · {budget.max_concurrency} at
                a time · at most {budget.max_model_calls_per_run} model calls and {budget.run_timeout_s}s per run.
              </p>
              <button type="submit" className="button"
                disabled={busy || !detail || (mode === "live_model" ? !options.live_available : !offlineAllowed)}>
                {runs > 1 ? `Start ${runs} runs` : "Start run"}
              </button>
              <p role="status" aria-live="polite">{message}</p>
            </form>
          )}
          {recent.length ? (
            <>
              <h2 className="section-title live-recent">Recent batches</h2>
              <ul className="conversation-list">
                {recent.map((listed) => {
                  // The shown batch is polled, so its copy is usually newer than the list's (found in the Phase 14
                  // screenshots: "0/1 finished" beside a finished run). The copy with more finished runs wins.
                  const b = shownBatch && shownBatch.batch_id === listed.batch_id && shownBatch.finished >= listed.finished
                    ? shownBatch : listed;
                  return (
                  <li key={b.batch_id}>
                    <button type="button" className="conversation-list__item" aria-current={batchId === b.batch_id ? "true" : undefined}
                      onClick={() => show(b.batch_id, b.runs[0].id)}>
                      <span>{b.config_name ?? b.run_ref} (v{b.config_version}) · {b.requested_runs} {b.requested_runs === 1 ? "run" : "runs"}</span>
                      <span className="muted">
                        {b.run_mode === "live_model" ? "live" : "offline"} · {b.finished}/{b.requested_runs} finished
                        {Object.keys(b.verdicts).length ? ` · ${Object.entries(b.verdicts).map(([v, n]) => `${v} ${n}`).join(", ")}` : ""}
                      </span>
                    </button>
                  </li>
                  );
                })}
              </ul>
            </>
          ) : null}
        </section>

        {runId ? (
          <RunView key={runId} runId={runId} onSummary={setSummary} onFinished={() => {
            refreshLists();
            if (batchId) getBatch(batchId).then(setBatch).catch(() => undefined);
          }} />
        ) : (
          <EmptyState title="No run selected">
            <p>Choose a test customer and start a run. Its conversation appears here as it happens.</p>
          </EmptyState>
        )}

        <div className="live-side">
        {summary && summary.verdict === "PASS" ? (
          <section className="agent-side live-result" aria-labelledby="result-heading" role="status">
            <h2 id="result-heading" className="section-title">Result</h2>
            <p>
              <strong>{summary.status === "completed" ? "Completed" : summary.status === "stopped" ? "Stopped" : "Failed"}:</strong>{" "}
              {summary.stopText}{summary.errorCode ? ` (${summary.errorCode})` : ""}.
            </p>
            {summary.claim ? <p className="muted">The test customer said: {summary.claim.replace(/_/g, " ")}.</p> : null}
            <p>
              Evaluation: {summary.verdict
                ? <StatusPill tone={VERDICT_TONE[summary.verdict] ?? "neutral"}>{summary.verdict}</StatusPill>
                : <span className="muted">not evaluated</span>}
            </p>
            {summary.conversationId ? (
              <div className="live-run__links">
                <Link className="button button--small" to={`/trace-evaluation?conversation=${encodeURIComponent(summary.conversationId)}`}>Open trace and evaluation</Link>
                <Link className="button button--secondary button--small" to={`/annotation?case=${encodeURIComponent(summary.conversationId)}`}>Review in Annotation</Link>
              </div>
            ) : null}
          </section>
        ) : null}
        {shownBatch ? (
          <BatchPanel batch={shownBatch} selectedRun={runId}
            onSelect={(id) => show(shownBatch.batch_id, id)}
            onStop={() => { stopBatch(shownBatch.batch_id).then(setBatch).catch(() => undefined); }} />
        ) : (
          <aside className="agent-side" aria-label="About live runs">
            <h2 className="section-title">How a run works</h2>
            <p className="muted">The test customer writes a message from its brief; the assistant answers with its tools; this
              repeats until the customer is done, the exchange limit is reached, or you press Stop. The run is then evaluated.</p>
          </aside>
        )}
        </div>
      </div>
    </div>
  );
}
