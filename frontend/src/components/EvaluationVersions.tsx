import { useState } from "react";
import { Link } from "react-router-dom";
import { reevaluateSeeded, type EvaluationVersions } from "../api/analytics";
import { StatusPill } from "./shared";

/**
 * Says when a dashboard counts results made with older evaluation logic, so old and new results are never mixed
 * silently (Phase 15). The illustrative seeded data can be re-evaluated here: offline, with no model calls, and the
 * earlier results are kept. Executed runs are only pointed to, because evaluating them again calls the judge model.
 */
export function EvaluationVersionsNotice({ versions, onUpdated }: {
  versions: EvaluationVersions | undefined;
  onUpdated: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  if (!versions) return null;
  const { current, older_seeded: seeded, older_executed: executed, older_versions: older } = versions;
  const logic = `${current.evaluator_version} / ${current.rubric_version}`;
  if (seeded + executed === 0) {
    return (
      <p className="versions-note versions-note--ok" aria-label="Evaluation logic">
        <StatusPill tone="ok">Current logic</StatusPill> Every stored conversation was scored with {logic}.
        {message ? ` ${message}` : ""}
      </p>
    );
  }
  const run = async () => {
    setBusy(true);
    try {
      const done = await reevaluateSeeded();
      setMessage(`Re-evaluated ${done.reevaluated} illustrative conversation${done.reevaluated === 1 ? "" : "s"}. Earlier results are kept.`);
      onUpdated();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "The re-evaluation failed.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="versions-note versions-note--warn" aria-label="Evaluation logic">
      <p>
        <StatusPill tone="warn">Older evaluation logic</StatusPill>{" "}
        {seeded + executed} conversation{seeded + executed === 1 ? "" : "s"} in the stored data {seeded + executed === 1 ? "was" : "were"} scored
        with {older.join(", ") || "older logic"}, not the current {logic}. Their results are counted as they were made.
        This count covers all stored data, not only the filters above.
      </p>
      {seeded > 0 ? (
        <p>
          <button type="button" className="button button--small" disabled={busy} onClick={run}>
            {busy ? "Re-evaluating…" : `Re-evaluate the ${seeded} illustrative conversation${seeded === 1 ? "" : "s"}`}
          </button>{" "}
          <span className="muted">Offline: no model calls. Each earlier result is kept as an older version.</span>
        </p>
      ) : null}
      {executed > 0 ? (
        <p className="muted">
          {executed} executed test run{executed === 1 ? "" : "s"} keep{executed === 1 ? "s" : ""} the older result. Evaluating
          them again calls the judge model, so do it per conversation in <Link to="/trace-evaluation">Trace &amp; Evaluation</Link>.
        </p>
      ) : null}
      {message ? <p role="status">{message}</p> : null}
    </section>
  );
}
