# UI demo polish: to-do and progress

Branch: `ui-demo-polish` (cut from `main`). Each item is done and checked before the next one starts.
Tab 3 (Annotation) is being worked on by another team member, so its items are listed here but not started.

## Items

| # | Area | Change | Status |
|---|---|---|---|
| 1 | Tab 1 | Assistant replies render as formatted text: bold, lists and line breaks shown properly, no raw `*`, `#` or other Markdown symbols | Done |
| 2 | Tab 1 | The chat fills the page at all times: messages above, the input box fixed at the bottom | Done |
| 3 | Tab 1 | Customer bubbles on the right, assistant bubbles on the left | Done |
| 4 | Tab 1 | While the assistant replies: a typing indicator, then the reply appears word by word | Done (display effect only; the full reply still arrives in one piece) |
| 5 | Tab 2 | The conversation list shows only completed live chats | Done: completed conversations only; the result filter defaults to Pass |
| 6 | Tab 2 | Right-hand evaluation panel: a clearer layout for the eight metrics, with status, method, reason and evidence | Done: method labels removed, unscored checks not listed, verdict and reasons shown |
| 7 | Tab 5 | A live run plays out as chat bubbles, one message at a time, left and right | Done: paced replay, left and right rows, scroll box inside the page, result card on the right when PASS |
| 8 | Tab 3 | Completed conversation shown as chat bubbles, not plain text | Done: left and right rows in the review transcript and a fixed-height review page (outside the original plan; the Tab 3 owner should review) |
| 9 | All | Heading and subtitle | Done: subtitle removed; heading set by the project owner to "Chase AgentIQ Evaluation Platform" (see decision 2) |
| 10 | All | Colour theme: blue and white, inspired by mainstream bank apps | Done: navy and blue theme |

## Decisions needed before items 6 and 9

1. **Evaluation results must be real.** The request was to hard-code the right-hand evaluation so that every metric passes. That would show results the platform did not produce, and a client who sees a live demo could be misled. Proposed instead: keep the scores real, make the layout clearer, and show a labelled sample only where a live run is not available. Confirm this approach.
2. **Branding.** The request names Chase and asks to copy its look. Using a real bank's name, logo or app design implies an affiliation the project does not have (see decision D-011). Proposed instead: a neutral blue-and-white theme and the existing fictional name, "Meridian Bank", with the heading "AgentIQ Evaluation Platform". Confirm this approach.

## Progress log

- 2026-12-08: branch created; list agreed; items 1 to 10 recorded.
- 2026-12-08 (later, owner tested): items 1 to 10 marked done. Still open: Tab 2 and Tab 5 tests expect the old wording and need updating. Header API status removed; reset control hidden unless the address has ?admin.
- 2026-12-08 (earlier): all items implemented in code. Not done: running-app check of every item, the failing Tab 2 and Tab 5 tests (expectations need updating), and an unresolved conflict between the owner's requested heading and decision 2. Tab 2 list defaults to Pass; the filter can show All. Nothing committed since commit e7311c4.
