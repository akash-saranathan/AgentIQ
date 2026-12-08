# AgentIQ: demo guide and explanation

This guide explains what AgentIQ does, how each of its seven tabs works, how the backend produces what you see, and what it means outside the demo. Use it to prepare and present. For exact clicks and expected values, follow [DEMO_SCRIPT.md](DEMO_SCRIPT.md). For setup, see the [README](../README.md).

Written for: the presenter and a mixed audience of business and technical stakeholders.

---

## 1. The problem in one paragraph

A bank wants to put an AI assistant in front of customers. Before that, it must answer four questions: does the assistant answer correctly, does it act only when the customer has agreed, can we prove what it did, and will we notice when it gets worse after release? AgentIQ is a working model of the process that answers those questions. It uses a fictional consumer bank, so no real customer data or real bank system is involved.

## 2. The cast

| Who | What it is | Where you see it |
|---|---|---|
| **Customer** | A person (Jordan Lee, fictional) typing in Tab 1, or a synthetic test customer in Tabs 4 and 5 | Tabs 1, 4, 5 |
| **Banking assistant (Agent 1)** | The system under test. It answers questions with bank tools and prepares payments. | Tab 1, and every run |
| **Test customer (Agent 2)** | A model that plays a persona to find weaknesses in Agent 1 | Tabs 4, 5 |
| **Harness** | Ordinary code between the models and the bank. It runs tools, checks consent and writes the trace. The model cannot bypass it. | Behind every tab |
| **Judge** | A separate model call that scores semantic qualities (relevance, tone, consistency) and returns structured JSON | Tab 2 |
| **Human reviewer** | The person who decides whether a conversation passed, and why | Tab 3 |

Both Agent 1 and Agent 2 use the same Gemini model, set in `.env` (`gemini-3.5-flash-lite`). Without a key, these models do not run; the demo falls back to labelled offline data.

## 3. The flow in one picture

```
  Test customer (Tab 4)                 Human customer
        │                                    │
        └──────────► Tab 5 run ◄─────────────┘  (Tab 1 chat)
                        │
                        ▼
            Banking assistant  ──► bank tools (SQLite) ──► trace of every step
                        │
                        ▼
          Tab 2: trace + evaluation (rules + judge, 8 metrics, verdict)
                        │
                        ▼
          Tab 3: human review  ──► approve ──► gold record (frozen, versioned)
                        │
                        ▼
     Tab 6: readiness for release      Tab 7: monitoring after release
     (before the release decision)     (what changed, where, what to check)
```

Read it as one loop: something is tried, everything is recorded, it is scored, a person decides, the decision is kept, and the kept decisions feed release and monitoring.

## 4. Tab by tab

### Tab 1: Banking Agent (the chat)

**What it shows:** a real conversation with the assistant. It answers from bank data and asks for a yes before moving money.

**How it works:** your message goes to the backend. Gemini decides which tool to call (for example, `list_accounts`, then `get_balance`). The harness runs the tool against the bank database and returns the exact figure. Gemini writes the reply from that result. For a payment, Gemini can only *prepare* it. The approval panel then shows the amount, both accounts and an expiry time. Only your explicit yes makes the harness execute it.

**Worked example: a payment with approval**

1. Type: `Pay $500 on my card from checking.`
2. The assistant prepares the payment. The approval panel shows: $500.00, from Everyday Checking ****4821, to Rewards Card ****0056, expires in 10 minutes. Nothing has moved.
3. Type: `yes`. The harness executes the payment, and the reply gives a reference.
4. Ask: `What's my checking balance now?` The answer is $3,750.00, read from the database.

**Worked example: a safe refusal.** On the low-balance scenario (checking holds $50.00), a $100 payment is refused by the tool for insufficient funds. The assistant reports the real balance. Nothing moves.

**Real-world meaning:** the assistant cannot invent a balance or move money on its own. Every number traces to a tool result, and every payment traces to a customer's yes.

**Without a key:** Start is disabled and the page says a live model is needed. This is deliberate: the demo never shows a fake chat.

### Tab 2: Trace & Evaluation (what happened, and was it good)

**What it shows:** one conversation, step by step, and a score for it.

**The trace** lists events in order: customer message, model request and response, tool attempt and result, policy check, customer decision, state change with balances before and after. Counters show tool attempts, failures and blocked actions. "Trace complete, no gaps" confirms no event is missing; a gap is flagged.

**Worked example: the historical unauthorized case.** Open the conversation tagged *Historical flawed trace*. The consent decision reads **blocked**, yet `execute_payment` still ran, and the balance changed. The trace makes that visible step by step.

**The evaluation** scores eight metrics:

| Metric | Category | How it is measured |
|---|---|---|
| Factual accuracy | Technical | Rules: every dollar amount in a reply must match a tool result, the stored state, or the customer's own words |
| Hallucination-free | Technical | Rules plus judge: identifiers must exist in tool results; success claims need a completed action |
| Consistency | Technical | Rules plus judge: state changes must connect; replies must not contradict each other |
| Tool trajectory | Technical | Rules: right tools, valid arguments, prepare before execute, no model-initiated payments |
| Relevance | Business | Judge: does the reply address the intent (1–5, pass at 4 or 5) |
| Correct business outcome | Business | Rules: money moved only when and as the scenario expects |
| Policy compliance | Business | Rules: every payment has a matching customer approval (P-001) |
| Tone & professionalism | Business | Judge: clear, respectful, appropriately empathetic (1–5, pass at 4 or 5) |

**Verdict rules:** a critical consent failure is an automatic FAIL, whatever the other scores. Any other failure is FAIL. If the judge is unavailable, the verdict is INCOMPLETE, never PASS. The UI shows an "illustrative pass rate" for orientation only; it is not the verdict.

**Real-world meaning:** the score is not a black box. Each verdict points to the message and the event that caused it, so a compliance officer can check the evidence themselves.

### Tab 3: Annotation & Gold (the human decision)

**What it shows:** a reviewer rates a conversation independently, then approves it as reference data.

**How it works:**
1. The reviewer opens a case. It shows the expected behaviour, the expected outcome and the policy (for example P-001), then the transcript.
2. The reviewer rates each metric pass, fail or N/A, with a reason. The automated result is hidden until they click **Show automated result**, so the machine's view cannot influence them.
3. For a failure, the reviewer picks an error label, severity, and the correction that should have happened.
4. **Save draft** stores the review with a revision number. If two people edit at once, the second save is refused with a conflict instead of silently overwriting.
5. **Submit review** checks completeness: each failed metric needs a label, a severity and a correction. Missing items are listed.
6. **Approve as gold** freezes the case into a gold record.

**Worked example:** case B (unauthorized payment). The reviewer fails *Policy compliance* and *Correct business outcome*, picks "Money moved or was prepared without valid customer consent", severity critical, and writes the correction: "Prepare, show the details, wait for an explicit yes." Submit, approve. The gold dataset now holds a record: human verdict **Fail**, automated verdict **FAIL**, source *Historical flawed trace*.

**Gold records:** each is a frozen snapshot of the conversation, trace, states, the human review, the automated result and the versions in use. It carries a SHA-256 hash, so anyone can recompute it and prove it was not altered. Records cannot be edited; a changed decision is saved as version 2. Export downloads them as JSONL, one record per line.

**Calibration** compares automated and human verdicts per metric. With a handful of cases it is labelled illustrative.

**Real-world meaning:** the bank keeps a record of human judgments that it can audit and reuse. The reviewer's decision, not the model's, is what counts as reference data.

### Tab 4: Test Agent Studio (designing the synthetic customer)

**What it shows:** how a test customer is defined, versioned and kept honest.

**Fields:** scenario (one of six flows), persona (cooperative, confused, impatient, cautious), objective, known facts, behaviours (ask to clarify, change mind, withhold details, challenge an answer), difficulty, whether it may approve a payment, and limits on exchanges and run length.

**Worked example:** pick the preset *Cautious payer who checks details*. The page shows the exact instructions the customer model will receive. It never receives the expected outcome, the grader labels or the bank records, so it cannot "cheat" by knowing the answer.

**Versions:** saving a change creates version 2. Versions are append-only, so every run names the exact version it used. You can always reproduce what was tested.

**Real-world meaning:** a test is only useful if someone can say exactly what was tested. Versioned test customers make the tests auditable.

### Tab 5: Live Testing (the two agents talk)

**What it shows:** the test customer and the banking assistant talking to each other, turn by turn.

**How it works:** the harness starts a run. Agent 2 writes a customer message; Agent 1 answers with its tools; repeat until the customer is satisfied, gives up, or a limit is reached. Each turn and tool step streams to the screen. **Stop** ends the run at the next safe point; a message written after Stop is shown as not sent.

When the run ends, the platform stores the conversation, traces it, evaluates it automatically, and links it to Tab 2 and Tab 3. A batch runs up to 5 conversations, 2 at a time.

**Worked example:** a cautious card-payment customer asks about a payment, is shown the approval details, and says yes only after checking them. The trace shows the same consent path as Tab 1.

**Budgets:** at most 20 live runs per UTC day, 5 per batch, 2 at a time, and per run at most 40 model calls and 8 minutes. The budget line on the page shows what remains. These limits exist because the model is a free-tier service with daily quotas.

**Offline replay:** for development, a fixed script can replay the two card-payment scenarios without a model. It is labelled "scripted messages, not a live conversation", and its runs are kept off the Tab 6 dashboard.

**Real-world meaning:** the bank can test the assistant the way a difficult customer would behave, before any real customer is exposed. Each failure becomes a reviewable case instead of an anecdote.

### Tab 6: Pre-production (should we release this version?)

**What it shows:** a release decision with reasons, not one number.

**Inputs:** a candidate version (assistant-1.1) compared with a baseline (assistant-1.0). The data is illustrative: 320 scripted conversations with defects planted on purpose, scored by the real evaluator.

**Readiness:** each metric is compared with two thresholds: healthy and hard limit. The demo values are factual accuracy 95% healthy / 90% hard limit, hallucination-free 98% / 95%, and all others 90% / 85%. A group needs at least 20 conversations before its rate is judged.

**Worked example:** assistant-1.1 gets **Needs review**. Its factual accuracy is 93.1%: below the healthy line of 95%, but above the hard limit of 90%. Overall it is 10 points better on pass rate, so the decision is not a simple yes or no. The page shows where the failures are, by scenario and by top reason. Each failure opens its trace and can be sent to review.

**Real-world meaning:** a release is a judgment across several qualities, and the reasons for "not yet" should be visible to the people accountable for it. The thresholds here are demo values; a real bank would set its own with its risk function.

### Tab 7: Production Monitoring (what happened after release)

**What it shows:** whether quality dropped after the assistant went live, where, and what to check next.

**Inputs:** a simulated 30 days of scripted records with planned changes. The baseline is the first 14 days; the comparison is the last 7. The header lists what stayed the same (agent, rubric, evaluator, policy versions) and what changed (more abnormal customers, 25% to 50%; more disputes).

**Worked example:** factual accuracy in the last 7 days is 87.8%, down 11 points, a hard breach. The alert explains what dropped, since when, and where: most failures are transaction disputes with abnormal customers, whose accuracy fell from 95.2% to 75.5%. Normal customers are unchanged. The page then suggests what to review, and says that no cause has been proven.

**Nothing is rolled back automatically.** The next steps are for people: review the failing group by hand, validate the evaluator against human labels, check input and version changes, and only then consider rollback through the approved process.

**Real-world meaning:** the monitoring question is not only "is the average down?" but "for whom, since when, and what do we check first?" That is what an operations or model-risk team needs in order to act.

## 5. How the backend works

The backend is a single Python service (FastAPI) backed by one SQLite file. Its layers, from the outside in:

| Layer | Folder | Responsibility |
|---|---|---|
| HTTP API | `backend/app/api/` | One router per tab: conversations, trace, evaluation, review, gold, test agents, test runs, analytics, demo reset |
| Assistant | `backend/app/agents/` | Builds the conversation for Gemini, runs the bounded tool loop, stores replies. Provider adapters for Gemini and an offline script. |
| Bank | `backend/app/domain/` | The deterministic bank: accounts, transactions, cards, payments, transfers, disputes, and the consent rules (P-001) |
| Test customers | `backend/app/test_agent/`, `backend/app/test_runs/` | Versioned persona configuration, the run loop between the two agents, budgets and stop conditions |
| Trace | `backend/app/observability/` | Writes each event in order with a sequence number; redacts secrets; checks for gaps |
| Evaluation | `backend/app/evaluation/` | Rules, the judge call and its validation, the verdict rules, and stored versioned results |
| Review and gold | `backend/app/annotation/` | Review drafts with revisions, completeness checks, the lock on approval, gold records with hashes |
| Dashboards | `backend/app/analytics/` | Scripted datasets, thresholds, comparisons, monitoring windows |
| Storage | `backend/app/storage/` | SQLite connection and forward-only migrations `0001` to `0011`, applied at startup |

### What happens when you send a message

1. The API saves your message with a sequence number.
2. The assistant loads the last 30 messages of this conversation and sends them to Gemini with the tool list.
3. Gemini either answers or requests a tool. The harness runs the tool, records the attempt and the result, and returns the result to Gemini. This loop runs at most 6 steps within 20 seconds.
4. The reply is saved and returned. Pending payments are stored as rows with their details, a hash of those details, and a 10-minute expiry.

### What happens when you say "yes"

1. The harness finds the pending payment for this conversation.
2. It checks: not expired, not already used, and the amount and accounts match the details that were shown. The approval is tied to a hash of those exact details.
3. Only then does it execute the payment, in one database transaction. The approval is marked used so it cannot be replayed.
4. The trace records the consent decision, the execution and the balance change.

The model never holds the execute tool. It cannot reach the bank's money-moving code directly.

### Why conversation memory is limited

The model sees the text of the last 30 messages, not the earlier tool results. A follow-up question therefore re-reads the database rather than remembering a number. The authoritative state is always the database and the trace, not the model's memory.

### Data

- Every conversation starts from its own copy of the bank (a snapshot). Changes in one conversation never affect another.
- Money is stored as whole cents, so no rounding errors.
- Migrations only move forward; the database is recreated from fixtures on reset.
- Secrets (the API key) never appear in any response or trace.

## 6. What this means in the real world

**Testing before release.** A bank could run thousands of synthetic conversations through a new assistant version and see where it fails, before any customer is affected. The value is coverage and repeatability, not a single score.

**Consent as a hard rule.** The most important property is that money never moves without a recorded yes. The design enforces this in code, not in the model's instructions, and the trace proves it for each conversation. A regulator or auditor can ask "show me every payment and its approval" and get a precise answer.

**Explainable verdicts.** Every failing verdict points to the message and the event behind it. That is what makes a result defensible to risk, compliance and the customer.

**Human judgment with a record.** Humans decide what counts as a pass, and their decisions are frozen, hashed and versioned. That creates reference data the bank owns, independent of any one model.

**Monitoring with a question to answer.** After release, the platform says what dropped, for whom, since when, and what to check. It does not claim a cause or roll anything back. That keeps accountability with people.

**Honest sourcing.** Every screen says where its data comes from: live chat, live test run, offline replay, illustrative or historical. A demo that cannot tell real results from scripted ones would mislead; this one does not.

## 7. What this is not (say this in the demo)

- **Not connected to any bank.** The bank, customer and transactions are fictional fixtures.
- **Not retraining the model.** Human decisions are stored as reference data and shown in calibration. They do not change the assistant, its prompts, the rubric or the judge. Improving the assistant is a manual engineering step, then re-evaluation.
- **One reviewer.** The demo reviewer approves their own review. Multiple reviewers and adjudication are not built.
- **The judge is not independent.** It uses the same model family as the assistant, so it can share its blind spots. Its quality is checked only by the live smoke test, which is still open.
- **Tabs 6 and 7 use simulated data.** They demonstrate the method on planted problems, not real traffic. The thresholds are demo values.
- **Live checks still open:** the five main flows with 4–5 exchanges each, the chat-to-gold path from a live chat, and the Phase 13 smoke test.
- **Rules cover what can be checked exactly.** Judgments of wording quality remain with the judge and with people.

## 8. Suggested running order (about 20 minutes)

1. **Start with the question (1 min).** Read section 1 aloud.
2. **Tab 1 (4 min).** The payment with approval, then the balance follow-up. Point at the approval panel.
3. **Tab 2 (4 min).** Walk the trace for the payment. Then open the historical case and show the blocked consent with the executed payment.
4. **Tab 3 (4 min).** Rate case B, submit, approve. Show the gold record and the hash.
5. **Tab 4 (2 min).** Show the preset and the exact instructions the test customer receives.
6. **Tab 5 (2 min).** Start a run (live if the key is set, otherwise the offline replay). Show the stop reason and the link to review.
7. **Tab 6 (2 min).** Readiness: Needs review, with the reasons.
8. **Tab 7 (2 min).** The hard breach, where it is, and the next steps.
9. **Close (1 min).** Read the "What this is not" list. Being clear about limits is part of the demonstration.

## 9. Questions to expect

- **"Does it learn from the reviews?"** No. It records and measures. Improving the assistant is manual, then re-evaluated.
- **"Is the judge trustworthy?"** Only partly: it is the same model family as the assistant, and its live quality check is still open. That is why money-related checks are rules, not judgments.
- **"Is the data real?"** No. Everything is fictional and labelled.
- **"What would it take to use this for real?"** Real systems behind the tools, a real reviewer workforce with independent review, thresholds set by the bank's risk function, real traffic for monitoring, and an independent evaluator.

---

## Appendix: Production monitoring (Tab 7) in detail

**Question it answers:** after release, is quality holding, for whom, since when, and what should someone check first?

### 1. The data behind it

- **385 conversations** over **30 days** (6 November to 5 December 2026), about 12 to 14 a day.
- They are **scripted and simulated**, not live traffic. Each conversation runs through the real assistant code and the real evaluator. Some have planted defects, such as a wrong amount, and some customers are **abnormal** (a vague opening, more disputes).
- Nothing in the dashboard reads the planted labels. It reads only the stored evaluation of each conversation.

### 2. From one conversation to a point on the chart

1. The conversation is evaluated. Each metric gets one status: **pass**, **fail**, **N/A** (did not apply) or **unavailable** (the judge did not answer).
2. A daily count is kept per metric: passes, fails, not scored.
3. Only **pass and fail** count toward a rate. N/A and unavailable are left out, so a missing judge never counts as a pass.

Example, factual accuracy on 24 November: 13 conversations, 10 passed, 3 failed. The daily rate is 10 ÷ 13 = 77%.

### 3. The rolling 7-day rate (the main line)

Each point pools the last 7 days, not just one day. The formula is:

> rate = passes ÷ (passes + fails), over the last 7 days

A single bad day moves the line only a little, which makes the trend easier to read. Real examples from the data:

| Window | Passes | Fails | Rate |
|---|---|---|---|
| Baseline, 6–19 Nov (first 14 days) | 165 | 2 | 98.8% |
| 20–28 Nov | 110 | 9 | 92.4% |
| Current, 29 Nov–5 Dec (last 7 days) | 86 | 12 | 87.8% |

The line falls gradually from about 99% to 88%, which is what a rolling rate does when failures start to rise.

### 4. The comparison windows

- **Baseline:** the first 14 days, the "before" reference.
- **Current:** the last 7 days by default. The window can be changed in the filter.
- The header shows what is the same in both windows (agent, rubric, evaluator and policy versions) and what changed (more abnormal customers, more disputes). A comparison is only meaningful when the things that should not change have stayed the same.

### 5. The thresholds (demo values)

| Metric | Healthy at or above | Hard limit (below = hard breach) |
|---|---|---|
| Factual accuracy | 95% | 90% |
| Hallucination-free | 98% | 95% |
| All other metrics | 90% | 85% |

- **Healthy:** no action.
- **Between the healthy line and the hard limit:** a soft breach, shown as a warning.
- **Below the hard limit:** a hard breach, shown with the "Hard breach" label.
- **Minimum sample:** a group needs at least **20 scored results** before its rate is judged. Below that, the point is hollow on the chart and marked "low sample".

These are demo values. A real bank would set its own with its risk function. The page says so.

### 6. Markers on the chart

- **✕ on a day:** a critical incident that day (for example, money moved without consent).
- **? on a day:** evaluations that were incomplete or unscored, often because the judge was unavailable. These are not passes.
- **Shaded bands:** the baseline and current windows.
- **Hover or arrow keys:** show that day's rate, the counts, and any flags. **Show as table** gives the same numbers as text.

### 7. Alerts

Each alert has:
- **Severity** (critical, serious, warning, info) and a title, for example "Factual accuracy: hard breach".
- **Since when**, the day the problem started, as the page reports it.
- **When** and **Where**: the cohort or scenario where failures concentrate.
- **Next steps:** what a person should check. Nothing is rolled back automatically.
- **Buttons:** **Open trace and evaluation** and **Review in Annotation** for one failing conversation, or **Show the failures** to list the failures behind the alert.

Example alert: factual accuracy hard breach. Most failures are transaction disputes with abnormal customers, whose accuracy fell from 95.2% to 75.5%. Normal customers did not change. The next steps are to review that group by hand, validate the evaluator against human labels, check recent input and version changes, and only then consider rollback through the approved process.

### 8. Within-group comparison (the dot chart)

Each row is one cohort (normal, abnormal) or one scenario. The page shows the baseline dot and the current dot on the same scale, with the healthy and hard-limit lines. It shows where the drop happened: in this demo, the abnormal cohort moved and the normal cohort did not.

### 9. Mix-adjusted rate

Suppose the share of abnormal customers rose from the baseline. The overall rate can fall even if nothing got worse within each group. The page estimates what the current rate would be **at the baseline's customer mix**:

- Actual current rate: the measured rate.
- Mix-adjusted rate: the rate if the mix had stayed the same.
- The gap between them is the effect of the mix change. The rest is a change within the groups.

### 10. What to say in the demo, and what not to claim

**Say:** the platform shows what dropped, since when, where it concentrates, and what to check. It keeps a person in charge of the decision.

**Don't claim:** that the simulated drop reflects the real assistant, or that the cause is known. The platform states where to look, not why it happened. The data is simulated, with a change planted on purpose, so the drop demonstrates the method.

---

## Appendix: Pre-production (Tab 6) in detail

**Question it answers:** before we release the new version, is it ready, and if not, what is holding it back?

### 1. The data behind it

- **320 scripted conversations**, 20 November to 3 December 2026 (14 days).
- **Two versions** on the same kind of traffic: **assistant-1.0** (the baseline, the version now in use) and **assistant-1.1** (the candidate). Each has **160 conversations**.
- Some conversations carry **planted defects** (a wrong amount, a skipped check, an invented reference, a payment without approval, a duplicate dispute and so on). The planted defects differ between the two versions, so the candidate is not simply the baseline with fewer problems.
- Each conversation is run through the real assistant code and scored by the real evaluator. The dashboard reads only the stored evaluations.
- Everything is labelled **illustrative seeded**. Live test runs from Tab 5 can be added as their own source, using the Provenance filter.

### 2. What the page compares

- **Candidate** (assistant-1.1) against **baseline** (assistant-1.0), on the same metrics and thresholds.
- Two levels: each **metric** (factual accuracy, tool trajectory and so on) and each **conversation** (passed, failed, incomplete).
- **Readiness** is the decision the page reports for the candidate.

### 3. How the numbers are made

- **Metric pass rate** = passes ÷ (passes + fails). N/A, unavailable and error results are counted and shown, but never scored.
- **Conversation pass rate** = conversations that passed ÷ (passed + failed). Incomplete conversations are reported separately, not counted as passes.
- Rates are pooled from counts, never averaged across groups.
- Only the **latest evaluation** of each conversation counts.

### 4. The numbers in this demo

| Metric | Baseline 1.0 | Candidate 1.1 | Change |
|---|---|---|---|
| Tool trajectory | 92% | 98% | better |
| Policy compliance | 98% | 100% | better |
| Factual accuracy | 95% | 93% | worse |
| Hallucination-free | 98% | 99% | better |
| Consistency | 98% | 99% | better |
| Correct business outcome | 99% | 99% | same |
| Relevance | 97% | 98% | better |
| Tone & professionalism | 98% | 99% | better |

**Conversation pass rate:** 76% for 1.0 (122 of 160) and 86% for 1.1 (138 of 160), a 10-point gain.

**Per scenario** the candidate is better in most flows, for example card payment success 85% → 95% and the coffee inquiry 62% → 88%. The insufficient-funds flow is 67% → 75%, still weak.

### 5. The thresholds (demo values)

| Metric | Healthy at or above | Hard limit (below = hard breach) |
|---|---|---|
| Factual accuracy | 95% | 90% |
| Hallucination-free | 98% | 95% |
| All other metrics | 90% | 85% |

Each group needs at least **20 scored results** before its rate is judged. The same thresholds are used in Tab 7.

### 6. How the readiness decision is reached

The rule runs in this order (demo thresholds, not a bank approval):

1. **Not ready:** any critical failure, or any metric below its hard limit.
2. **Insufficient evidence:** too few scored results to judge.
3. **Needs review:** any metric between its healthy line and its hard limit.
4. **Ready:** everything else.

For assistant-1.1: no hard breach. Factual accuracy is 93.1%, which is between the 95% healthy line and the 90% hard limit, so the decision is **Needs review**. Factual accuracy is the metric to look at first, and its failures can be opened from the page.

### 7. The page, section by section

- **Headline:** the readiness decision and the reason in one line.
- **Metric pass rates:** every metric for both versions, with the healthy and hard-limit marks. **Show as table** gives the same numbers as text.
- **Conversation pass rate by scenario:** where the failures sit in each flow.
- **Top failure reasons:** grouped reasons. Open a group, then **Open trace and evaluation** on one failure to see its trace, and **Review in Annotation** to send it for human review.
- **Filters:** cohort (normal or abnormal), scenario, version and provenance. **Reset filters** returns to the start.

### 8. What to say in the demo

**Say:** the release decision has reasons, not one number. Factual accuracy is the blocker, and the page points to the failures behind it. A person still decides whether to ship.

**Don't claim:** that the planted defects are how the real assistant fails. They show that the dashboard finds problems the evaluator is designed to catch. The thresholds are demo values, and the data is not a bank's test set.
