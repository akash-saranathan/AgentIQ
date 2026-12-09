import { Fragment, useEffect, useMemo, useState, type ReactNode } from "react";
import { AGENT_NAME } from "./shared";

/** Plain text only. Bold markers (**text**) from the model are removed, not shown as bold; React escapes the rest. */
function inline(text: string): ReactNode[] {
  return [<Fragment key={0}>{text.replace(/\*\*/g, "")}</Fragment>];
}

const BULLET = /^\s*[-*•]\s+/;

/**
 * Removes what a person would never type in a chat: escaped Markdown (\*), code quotes (`) and masked account numbers
 * written as asterisks, shown instead the way banks show them ("...4821"). The stored text is not changed.
 */
export function cleanReply(text: string): string {
  return text
    .replace(/\r/g, "")
    .replace(/\\([*_`#])/g, "$1")
    .replace(/`/g, "")
    .replace(/[*xX•]{3,}(?=\d{4}\b)/g, "...");
}

/**
 * Shows an assistant or customer message as readable text: paragraphs and bullet lists, no bold.
 * Stray Markdown markers (heading hashes, bullet asterisks) are removed rather than shown.
 */
export function FormattedText({ text }: { text: string }) {
  const blocks = cleanReply(text).split(/\n\s*\n/).filter((b) => b.trim() !== "");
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

/** Shows a new reply word by word, like a chat assistant typing it out. The full text is shown at the end, or at once
 * when `instant` is set. */
export function RevealText({ text, instant = false }: { text: string; instant?: boolean }) {
  const tokens = useMemo(() => text.split(/(?<=\s)/), [text]);
  const step = Math.min(REVEAL_MAX_STEP_MS, Math.max(8, REVEAL_TOTAL_MS / Math.max(1, tokens.length)));
  const [shown, setShown] = useState(0);

  useEffect(() => {
    if (instant || shown >= tokens.length) return;
    const timer = window.setTimeout(() => setShown((n) => n + 1), step);
    return () => window.clearTimeout(timer);
  }, [instant, shown, tokens.length, step]);

  return <FormattedText text={instant ? text : tokens.slice(0, shown).join("")} />;
}

/** The three dots an assistant shows while it is working on a reply. */
export function TypingDots() {
  return (
    <span className="typing" role="img" aria-label={`${AGENT_NAME} is typing`}>
      <span /><span /><span />
    </span>
  );
}
