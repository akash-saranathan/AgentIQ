import { useEffect, useRef, useState } from "react";
import { resetDemo } from "../api/demo";
import { forgetTabLocations } from "./tabMemory";

/** Sidebar control that deletes every stored record so the demo starts again from its fixtures (D-113). */
export function DemoReset() {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const openerRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);

  // The safe choice has focus when the dialog opens, so Enter alone never resets.
  useEffect(() => { if (open) cancelRef.current?.focus(); }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) { setOpen(false); setError(null); openerRef.current?.focus(); }
      if (e.key !== "Tab" || !dialogRef.current) return;
      // Keep focus inside the dialog while it is open.
      const items = Array.from(dialogRef.current.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"));
      if (items.length === 0) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, busy]);

  function close() {
    setOpen(false);
    setError(null);
    openerRef.current?.focus();
  }

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      await resetDemo();
      forgetTabLocations(); // the remembered selections point at deleted records
      window.location.assign("/banking-agent"); // a full reload, so no page keeps showing deleted records
    } catch (e) {
      setError(e instanceof Error ? e.message : "The reset failed. Nothing was deleted.");
      setBusy(false);
    }
  }

  return (
    <div className="sidebar__footer">
      <button ref={openerRef} type="button" className="button button--secondary button--small" onClick={() => setOpen(true)}>
        Reset demo data…
      </button>
      {open ? (
        <div className="modal-backdrop">
          <div ref={dialogRef} className="modal" role="dialog" aria-modal="true" aria-labelledby="reset-title" aria-describedby="reset-body">
            <h2 id="reset-title" className="section-title">Reset demo data?</h2>
            <div id="reset-body">
              <p>This permanently deletes every conversation, trace, evaluation, review, gold record, test customer and test run.</p>
              <p>It keeps the code and the fixed demo fixtures: the banking data, the three review cases and both
                illustrative dashboard datasets are rebuilt from them when you next open their tab.</p>
            </div>
            {error ? <p role="alert" className="form-error">{error}</p> : null}
            <div className="modal__actions">
              <button ref={cancelRef} type="button" className="button button--secondary" onClick={close} disabled={busy}>Cancel</button>
              <button type="button" className="button button--danger" onClick={confirm} disabled={busy}>
                {busy ? "Resetting…" : "Delete everything and reset"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
