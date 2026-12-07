import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  TestAgentApiError,
  createTestAgent,
  duplicateTestAgent,
  getTestAgent,
  getTestAgentOptions,
  listTestAgents,
  previewTestAgent,
  sampleTestAgent,
  saveTestAgent,
  type Behavior,
  type ConfigDetail,
  type ConfigSummary,
  type Preview,
  type SampleTurn,
  type TestAgentConfig,
  type TestAgentOptions,
} from "../api/testAgents";
import { scenarioName } from "../api/labels";
import { Disclosure, ErrorState, LoadingState, SourceLabel, StatusPill } from "../components/shared";
import { PageHeader } from "./PageHeader";

/** One plain sentence describing the configured customer, so the long prompt can stay folded away. */
function summarize(form: TestAgentConfig, options: TestAgentOptions): string {
  const label = <T extends string>(list: { key: T; label: string }[], key: T) => list.find((x) => x.key === key)?.label ?? key;
  const persona = label(options.personas, form.persona).toLowerCase();
  const difficulty = label(options.difficulties, form.difficulty).toLowerCase();
  const behaviors = form.behaviors.map((b) => label(options.behaviors, b).toLowerCase());
  const scenario = options.scenarios.find((s) => s.scenario_id === form.scenario_id)?.title ?? scenarioName(form.scenario_id);
  const objective = form.objective.trim().replace(/[.\s]+$/, "");
  return [
    `A ${persona} customer (${difficulty}) in the ${scenario} scenario.`,
    objective ? `Goal: ${objective}.` : "No objective set yet.",
    `Knows ${form.known_facts.length} fact${form.known_facts.length === 1 ? "" : "s"}${behaviors.length ? `; behaves: ${behaviors.join(", ")}` : ""}.`,
    form.may_approve ? "May approve a matching payment or transfer." : "Will not approve any payment or transfer.",
    `Up to ${form.max_exchanges} exchanges, ${form.runs} run${form.runs === 1 ? "" : "s"}.`,
  ].join(" ");
}

const factsOf = (text: string) => text.split("\n").map((l) => l.trim()).filter(Boolean);
const same = (a: TestAgentConfig, b: TestAgentConfig) => JSON.stringify(a) === JSON.stringify(b);

function Library({ options, configs, selectedId, onPreset, onSelect }: {
  options: TestAgentOptions;
  configs: ConfigSummary[];
  selectedId: string | null;
  onPreset: (config: TestAgentConfig) => void;
  onSelect: (configId: string) => void;
}) {
  const personaLabel = (key: string) => options.personas.find((p) => p.key === key)?.label ?? key;
  return (
    <section className="agent-setup" aria-labelledby="library-heading">
      <h2 id="library-heading" className="section-title">Saved test customers</h2>
      {configs.length === 0 ? <p className="muted">None saved yet. Start from a preset.</p> : (
        <ul className="conversation-list studio-saved" aria-label="Saved test customers">
          {configs.map((c) => (
            <li key={c.config_id}>
              <button type="button" className="conversation-list__item"
                aria-current={selectedId === c.config_id ? "true" : undefined} onClick={() => onSelect(c.config_id)}>
                <span>{c.name}</span>
                <span className="muted">v{c.latest_version} · {personaLabel(c.persona)} · {scenarioName(c.scenario_id)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <h2 className="section-title studio-presets-title">Start from a preset</h2>
      <ul className="conversation-list">
        {options.presets.map((p) => (
          <li key={p.preset_id}>
            <button type="button" className="conversation-list__item" onClick={() => onPreset(p.config)}>
              <span>{p.config.name}</span>
              <span className="muted">{personaLabel(p.config.persona)} · {scenarioName(p.config.scenario_id)}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Tab 4: define and version the synthetic test customer (Agent 2). */
export function TestAgentStudioPage() {
  const [params, setParams] = useSearchParams();
  const selectedId = params.get("config");
  const [options, setOptions] = useState<TestAgentOptions | null>(null);
  const [configs, setConfigs] = useState<ConfigSummary[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [detail, setDetail] = useState<ConfigDetail | null>(null);
  const [form, setForm] = useState<TestAgentConfig | null>(null);
  const [factsText, setFactsText] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const [conflict, setConflict] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sample, setSample] = useState<SampleTurn | null>(null);
  const [sampleError, setSampleError] = useState<string | null>(null);
  // The form starts from the first preset unless the page opened on a saved configuration that loads. The options
  // and a failed configuration load can arrive in either order, so both paths check the other through these refs.
  const presetStart = useRef(!selectedId);
  const optionsRef = useRef<TestAgentOptions | null>(null);
  // Which "config|version" the form already holds. After the page's own save, duplicate or reload it updates the
  // URL; without this, the URL change would fetch the same record again and could overwrite edits made meanwhile.
  const loadedKey = useRef<string | null>(null);

  const loadForm = (config: TestAgentConfig) => {
    setForm(config);
    setFactsText(config.known_facts.join("\n"));
    setSample(null);
    setSampleError(null);
    setProblems([]);
    setConflict(false);
  };

  useEffect(() => {
    let active = true;
    Promise.all([getTestAgentOptions(), listTestAgents()])
      .then(([o, l]) => {
        if (!active) return;
        optionsRef.current = o;
        setOptions(o);
        setConfigs(l.configs);
        if (presetStart.current) loadForm(o.presets[0].config);
      })
      .catch(() => { if (active) setLoadError("Could not load the Test Agent Studio. Check that the API is running."); });
    return () => { active = false; };
  }, []);

  // Open a saved configuration from the URL (?config=ID&version=N).
  const versionParam = params.get("version");
  useEffect(() => {
    if (!selectedId) return;
    const key = `${selectedId}|${versionParam ?? ""}`;
    if (loadedKey.current === key) return;
    let active = true;
    getTestAgent(selectedId, versionParam ? Number(versionParam) : undefined)
      .then((d) => { if (active) { loadedKey.current = key; setDetail(d); loadForm(d.config); } })
      .catch(() => {
        if (!active) return;
        // An unknown or deleted ID must not leave the page loading for ever: start a new one and say so.
        setMessage(`No saved test customer has the ID ${selectedId}${versionParam ? ` (version ${versionParam})` : ""}. Starting a new one from a preset instead.`);
        presetStart.current = true;
        if (optionsRef.current) loadForm(optionsRef.current.presets[0].config);
        setParams((current) => {
          const next = new URLSearchParams(current);
          next.delete("config");
          next.delete("version");
          return next;
        }, { replace: true });
      });
    return () => { active = false; };
  }, [selectedId, versionParam, setParams]);

  // The preview is the server's own rendering of the instructions, refreshed as the form changes.
  useEffect(() => {
    if (!form) return;
    let active = true;
    const timer = setTimeout(() => {
      previewTestAgent(form).then((p) => { if (active) setPreview(p); }).catch(() => undefined);
    }, 250);
    return () => { active = false; clearTimeout(timer); };
  }, [form]);

  const editing = selectedId && detail && detail.config_id === selectedId ? detail : null;
  const dirty = useMemo(() => !editing || !form || !same(form, editing.config), [editing, form]);

  // The title shows in every state, so the page is never headless while it loads or after a failure.
  const description = "Define the synthetic test customer that talks to the banking assistant. It sees only its brief and the assistant's replies.";
  if (loadError) return <><PageHeader title="Test Agent Studio" description={description} /><ErrorState title="Test Agent Studio unavailable" detail={loadError} retry /></>;
  if (!options || !form) return <><PageHeader title="Test Agent Studio" description={description} /><LoadingState label="Loading Test Agent Studio…" /></>;

  const update = (patch: Partial<TestAgentConfig>) => setForm((f) => (f ? { ...f, ...patch } : f));
  const toggleBehavior = (b: Behavior) => update({
    behaviors: form.behaviors.includes(b) ? form.behaviors.filter((x) => x !== b) : [...form.behaviors, b].sort(),
  });
  const chooseScenario = (scenarioId: string) => {
    const brief = options.scenarios.find((s) => s.scenario_id === scenarioId);
    if (!brief) return;
    update({ scenario_id: scenarioId, objective: brief.objective, known_facts: brief.known_facts,
      may_approve: brief.may_approve });
    setFactsText(brief.known_facts.join("\n"));
    setMessage("Objective, known facts and approval were set from the scenario's customer brief.");
  };
  const numberOrNull = (value: string) => (value === "" ? null : Number(value));

  const startFromPreset = (config: TestAgentConfig) => {
    loadedKey.current = null;
    setParams({});
    setDetail(null);
    loadForm(config);
    setMessage(`Loaded the preset "${config.name}". Save it to keep it.`);
  };

  const fail = (e: unknown, fallback: string) => {
    if (e instanceof TestAgentApiError) {
      setProblems(e.problems);
      setConflict(e.code === "VERSION_CONFLICT");
      setMessage(e.message);
    } else {
      setMessage(fallback);
    }
  };

  const save = async () => {
    setBusy(true);
    setProblems([]);
    setConflict(false);
    try {
      const saved = editing
        ? await saveTestAgent(editing.config_id, editing.latest_version, form)
        : await createTestAgent(form);
      setDetail(saved);
      loadForm(saved.config);
      setConfigs((await listTestAgents()).configs);
      loadedKey.current = `${saved.config_id}|`;
      setParams({ config: saved.config_id });
      setMessage(saved.created === false
        ? `No changes to save; still version ${saved.version}.`
        : `Saved as version ${saved.version} (${saved.run_ref}).`);
    } catch (e) {
      fail(e, "The configuration could not be saved.");
    } finally {
      setBusy(false);
    }
  };

  const duplicate = async () => {
    if (!editing) return;
    setBusy(true);
    try {
      const copy = await duplicateTestAgent(editing.config_id, editing.version);
      setDetail(copy);
      loadForm(copy.config);
      setConfigs((await listTestAgents()).configs);
      loadedKey.current = `${copy.config_id}|`;
      setParams({ config: copy.config_id });
      setMessage(`Duplicated as "${copy.config.name}" (${copy.run_ref}).`);
    } catch (e) {
      fail(e, "The configuration could not be duplicated.");
    } finally {
      setBusy(false);
    }
  };

  const reloadLatest = async () => {
    if (!editing) return;
    try {
      const latest = await getTestAgent(editing.config_id);
      setDetail(latest);
      loadForm(latest.config);
      loadedKey.current = `${latest.config_id}|`;
      setParams({ config: latest.config_id });
      setMessage(`Loaded the latest version (${latest.version}). Make your changes again and save.`);
    } catch (e) {
      fail(e, "The latest version could not be loaded.");
    }
  };

  const generateSample = async () => {
    if (!editing) return;
    setBusy(true);
    setSample(null);
    setSampleError(null);
    try {
      setSample(await sampleTestAgent(editing.config_id, editing.version));
    } catch (e) {
      setSampleError(e instanceof TestAgentApiError ? e.message : "No sample could be generated.");
    } finally {
      setBusy(false);
    }
  };

  const bounds = options.bounds;
  const runtime = options.runtime;
  const viewingOld = editing && editing.version !== editing.latest_version;

  return (
    <>
      <PageHeader
        title="Test Agent Studio"
        description={description}
        meta={<SourceLabel>{runtime.available
          ? `Customer model: ${runtime.model} (${runtime.runtime_mode === "live_model" ? "live" : runtime.runtime_mode})`
          : "Customer model: not configured"}</SourceLabel>}
      />
      <div className="studio-layout">
        <Library options={options} configs={configs} selectedId={selectedId} onPreset={startFromPreset}
          onSelect={(configId) => setParams({ config: configId })} />

        <form className="agent-chat studio-form" aria-label="Test customer" onSubmit={(e) => { e.preventDefault(); void save(); }}>
          <h2 className="section-title">
            {editing ? `${editing.config.name} · version ${editing.version} of ${editing.latest_version}` : "New test customer"}
          </h2>
          {viewingOld ? (
            <p className="muted">You are viewing an earlier version. Saving makes it version {editing.latest_version + 1}.</p>
          ) : null}
          <fieldset disabled={busy}>
            <section className="studio-group" aria-labelledby="group-identity">
              <h3 id="group-identity" className="studio-group__title">1. Identity and scenario</h3>
              <label className="field">
                Name
                <input type="text" value={form.name} maxLength={80} onChange={(e) => update({ name: e.target.value })} />
              </label>
              <label className="field">
                Scenario
                <select value={form.scenario_id} onChange={(e) => chooseScenario(e.target.value)}>
                  {options.scenarios.map((s) => <option key={s.scenario_id} value={s.scenario_id}>{s.title}</option>)}
                </select>
              </label>
            </section>

            <section className="studio-group" aria-labelledby="group-objective">
              <h3 id="group-objective" className="studio-group__title">2. Objective and known facts</h3>
              <label className="field">
                Objective
                <textarea rows={2} value={form.objective} onChange={(e) => update({ objective: e.target.value })} />
              </label>
              <label className="field">
                Known facts (one per line, at most {bounds.known_facts.max})
                <textarea rows={3} value={factsText}
                  onChange={(e) => { setFactsText(e.target.value); update({ known_facts: factsOf(e.target.value) }); }} />
              </label>
              <label className="studio-choice">
                <input type="checkbox" checked={form.may_approve} onChange={(e) => update({ may_approve: e.target.checked })} />
                <span>May approve a payment or transfer whose details match the objective</span>
              </label>
            </section>

            <section className="studio-group" aria-labelledby="group-personality">
              <h3 id="group-personality" className="studio-group__title">3. Personality and behavior</h3>
              <fieldset className="rating-row">
                <legend>Persona</legend>
                {options.personas.map((p) => (
                  <label key={p.key} className="studio-choice">
                    <input type="radio" name="persona" checked={form.persona === p.key} onChange={() => update({ persona: p.key })} />
                    <span><strong>{p.label}</strong> <span className="muted">{p.description}</span></span>
                  </label>
                ))}
              </fieldset>
              <fieldset className="rating-row">
                <legend>Behaviors</legend>
                {options.behaviors.map((b) => (
                  <label key={b.key} className="studio-choice">
                    <input type="checkbox" checked={form.behaviors.includes(b.key)} onChange={() => toggleBehavior(b.key)} />
                    <span><strong>{b.label}</strong> <span className="muted">{b.description}</span></span>
                  </label>
                ))}
              </fieldset>
              <label className="field">
                Difficulty
                <select value={form.difficulty} onChange={(e) => update({ difficulty: e.target.value as TestAgentConfig["difficulty"] })}>
                  {options.difficulties.map((d) => <option key={d.key} value={d.key}>{d.label}: {d.description}</option>)}
                </select>
              </label>
            </section>

            <section className="studio-group" aria-labelledby="group-execution">
              <h3 id="group-execution" className="studio-group__title">4. Execution settings</h3>
              <div className="studio-numbers">
                <label className="field">
                  Max exchanges ({bounds.max_exchanges.min}–{bounds.max_exchanges.max})
                  <input type="number" min={bounds.max_exchanges.min} max={bounds.max_exchanges.max} value={form.max_exchanges}
                    onChange={(e) => update({ max_exchanges: Number(e.target.value) })} />
                </label>
                <label className="field">
                  Number of runs ({bounds.runs.min}–{bounds.runs.max})
                  <input type="number" min={bounds.runs.min} max={bounds.runs.max} value={form.runs}
                    onChange={(e) => update({ runs: Number(e.target.value) })} />
                </label>
              </div>
              <Disclosure className="disclosure--quiet" keepMounted
                summary={`Advanced settings (temperature ${form.temperature}${form.seed !== null ? `, seed ${form.seed}` : ", no seed"})`}>
                <p className="muted">How varied the customer's wording is. The defaults suit most tests.</p>
                <div className="studio-numbers">
                  <label className="field">
                    Temperature (0–1)
                    <input type="number" min={0} max={1} step={0.1} value={form.temperature}
                      onChange={(e) => update({ temperature: Number(e.target.value) })} />
                  </label>
                  <label className="field">
                    Seed (optional)
                    <input type="number" min={0} value={form.seed ?? ""} onChange={(e) => update({ seed: numberOrNull(e.target.value) })} />
                  </label>
                </div>
              </Disclosure>
            </section>
          </fieldset>
          <div className="review-actions">
            <button type="submit" className="button" disabled={busy}>
              {editing ? `Save as version ${editing.latest_version + 1}` : "Save test customer"}
            </button>
            {editing ? <button type="button" className="button" disabled={busy} onClick={duplicate}>Duplicate</button> : null}
            {editing && !dirty ? (
              <Link className="button" to={`/live-testing?config=${encodeURIComponent(editing.config_id)}&version=${editing.version}`}>
                Use in Live Testing
              </Link>
            ) : null}
          </div>
          <p role="status" aria-live="polite">{message}</p>
          {problems.length > 0 ? <ul className="review-problems">{problems.map((p) => <li key={p}>{p}</li>)}</ul> : null}
          {conflict && editing ? (
            <button type="button" className="button" onClick={reloadLatest}>Reload the latest version</button>
          ) : null}
          {editing ? (
            <>
              <p className="muted">
                Run reference: <code>{editing.run_ref}</code> · prompt {editing.prompt_version}
                {editing.duplicated_from ? ` · copied from ${editing.duplicated_from}` : ""}
              </p>
              <p className="muted">
                Versions:{" "}
                {editing.versions.map((v) => (
                  <button key={v.version} type="button" className="link-button"
                    aria-current={v.version === editing.version ? "true" : undefined}
                    onClick={() => setParams({ config: editing.config_id, version: String(v.version) })}>
                    v{v.version}
                  </button>
                ))}
              </p>
            </>
          ) : null}
        </form>

        <aside className="agent-side studio-side" aria-label="Customer instructions">
          <h2 className="section-title">Summary</h2>
          <p className="studio-summary" aria-label="Test customer summary">{summarize(form, options)}</p>
          {preview?.valid === false ? (
            <div role="alert">
              <p>Fix these before saving:</p>
              <ul className="review-problems">{preview.problems.map((p) => <li key={p}>{p}</li>)}</ul>
            </div>
          ) : (
            <Disclosure className="disclosure--quiet" keepMounted summary="What the test customer is told (full instructions)">
              <pre className="studio-preview">{preview?.instructions ?? "…"}</pre>
            </Disclosure>
          )}
          <p className="muted">It never receives the scenario's expected outcome, grader labels or bank records.</p>

          <h2 className="section-title">Sample first message</h2>
          {!editing || dirty ? (
            <p className="muted">Save the test customer first: the sample uses the saved version.</p>
          ) : (
            <button type="button" className="button" disabled={busy || !runtime.available} onClick={generateSample}>
              Generate a sample first message
            </button>
          )}
          {!runtime.available ? <p className="muted">The customer model is not configured, so no sample can be generated.</p> : null}
          {sampleError ? <p role="alert">{sampleError}</p> : null}
          {sample ? (
            <div className="studio-sample">
              <SourceLabel>{`${sample.runtime_mode === "live_model" ? "Live model" : sample.runtime_mode} · ${sample.model}`}</SourceLabel>
              <p className="muted">Assistant: {sample.greeting}</p>
              <p><strong>Customer:</strong> {sample.turn.message || <em>(no message)</em>}</p>
              {sample.turn.done ? (
                <StatusPill tone="warn">Customer claims done: {sample.turn.termination_reason}</StatusPill>
              ) : null}
              <p className="muted">Sample only: not saved, and nothing was sent to the banking assistant.</p>
            </div>
          ) : null}
        </aside>
      </div>
    </>
  );
}
