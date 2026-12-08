import { Fragment, useEffect, useMemo, useState, type ReactNode } from "react";

/** Bold (**text**) inside one line. Anything else is plain text; React escapes it, so no HTML can get through. */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/g).filter((part) => part !== "").map((part, i) =>
    part.length > 4 && part.startsWith("**") && part.endsWith("**")
      ? <strong key={i}>{part.slice(2, -2)}</strong>
      : <Fragment key={i}>{part}</Fragment>);
}

const BULLET = /^\s*[-*•]\s+/;

/**
 * Shows an assistant or customer message as readable text: paragraphs, bullet lists and bold.
 * Stray Markdown markers (heading hashes, bullet asterisks) are removed rather than shown.
 */
export function FormattedText({ text }: { text: string }) {
  const blocks = text.replace(/\r/g, "").split(/\n\s*\n/).filter((b) => b.trim() !== "");
  return (
    <div className="reply">
      {blocks.map((block, bi) => {
        const lines = block.split("\n").map((l) => l.replace(/^\s*#{1,6}\s*/, "").trimEnd()).filter((l) => l.trim() !== "");
        if (lines.length > 0 && lines.every((l) => BULLET.test(l))) {
          return (
            <ul key={bi} className="reply__list">
              {lines.map((l, i) => <li key={i}>{inline(l.replace(BULLET, ""))}</li>)}
            </ul>
          );
        }
        return (
          <p key={bi} className="reply__p">
            {lines.map((l, i) => (
              <Fragment key={i}>{i > 0 ? <br /> : null}{inline(l.replace(/\*\*\s*$/, "").replace(/^\s*\*\s*/, ""))}</Fragment>
            ))}
          </p>
        );
      })}
    </div>
  );
}

// Words appear one by one. The whole reply takes about 0.6 s at most, however long it is.
const REVEAL_TOTAL_MS = 600;
const REVEAL_MAX_STEP_MS = 40;

/** Shows a new reply word by word, like a chat assistant typing it out. The full text is shown at the end. */
export function RevealText({ text }: { text: string }) {
  const tokens = useMemo(() => text.split(/(?<=\s)/), [text]);
  const step = Math.min(REVEAL_MAX_STEP_MS, Math.max(8, REVEAL_TOTAL_MS / Math.max(1, tokens.length)));
  const [shown, setShown] = useState(0);

  useEffect(() => {
    if (shown >= tokens.length) return;
    const timer = window.setTimeout(() => setShown((n) => n + 1), step);
    return () => window.clearTimeout(timer);
  }, [shown, tokens.length, step]);

  return <FormattedText text={tokens.slice(0, shown).join("")} />;
}

/** The three dots an assistant shows while it is working on a reply. */
export function TypingDots() {
  return (
    <span className="typing" role="img" aria-label="Assistant is typing">
      <span /><span /><span />
    </span>
  );
}
