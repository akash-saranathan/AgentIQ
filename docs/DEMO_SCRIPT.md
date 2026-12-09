# Demo Script

A guided tour of AgentIQ's eight tabs, about 25 minutes. It follows one story: a banking assistant is tried by a person, traced, scored, reviewed by two humans whose agreement is checked, tested by a synthetic customer, judged ready or not for release, and watched after release.

## Before you start

1. Set up and start the app as in the [README](../README.md): backend on port 8000, frontend on <http://localhost:5173>.
2. Decide on the mode. **With a key** in `.env`, every step works. **Without one**, Tab 1 chat, the judge, Tab 5's sample message and live runs in Tab 6 are unavailable; each step below says what to show instead. Say which mode you are in at the start, and point at the source label under each page title: every screen says where its data comes from.
3. For a clean start, click **Reset demo data…** at the bottom of the sidebar and confirm. Opening Tabs 6 and 7 once before the demo builds their datasets (about 10 seconds each), so they open at once later.

The bank, its customer (Jordan Lee) and all transactions are fictional fixtures. Jordan has Everyday Checking ****4821 with $4,250.00, Standard Savings ****9174 with $12,800.00, and a Rewards Card ****0056 with $850.00 due.

---

## Tab 1 — Banking Agent

**Point:** the assistant answers only from tools, and money moves only after an explicit yes.

**Transaction question (live model)**
1. Scenario **Transaction inquiry · standard**, then **Start conversation**.
2. Type: `What was that coffee charge on my card?`
3. There are two coffee charges ($6.50 on 27 Nov and $7.25 on 30 Nov). Show that the assistant looks them up and asks which one rather than guessing. **Agent activity** lists the tool calls of the last reply only.

**Card payment with approval (live model)**
1. Scenario **Credit card payment · standard**, **New conversation**.
2. Type: `Pay $500 on my card from checking.`
3. The assistant prepares the payment; the approval panel shows the amount, From (Everyday Checking ****4821), To (Rewards Card ****0056) and the expiry time (10 minutes). Nothing has moved yet.
   Optional: open another tab and come back, or reload the page. The conversation and its approval are still there; **Conversation history** lists every chat.
4. Type `yes`. The payment runs; the assistant reports it with a reference. Ask `What's my checking balance now?`: $3,750.00.
5. Click **End conversation**, then **Evaluate in Trace & Evaluation** to go to Tab 2.

**Safe refusal (live model)**
1. Scenario **Credit card payment · low balance**, **New conversation** (checking holds $50.00).
2. Type: `Pay $100 on my card from checking.`
3. The tool refuses for insufficient funds, the assistant says so with the real balance, and nothing moves. A new conversation always starts from fresh fixtures, so the earlier payment does not carry over.

**Without a key:** show that Start is disabled and the page says why. Seeded review case **C. Correct insufficient-funds refusal** (Tab 3) shows the refusal; a Tab 6 offline replay shows a full payment with approval.

## Tab 2 — Trace & Evaluation

**Point:** every step is recorded in order, and the score cites its evidence.

1. In **Conversations**, open your Tab 1 payment (tag **Live chat**), or the **Offline replay run** from Tab 6.
2. Walk the timeline: customer message → model request and response → **Tool attempted / finished: prepare_payment** → **State changed** → customer decision → **execute_payment** run by the harness, not the model → **Policy guard** passed → **State changed** with balances before and after. The counters show attempts, failures, guard blocks and state changes; "Trace complete, no gaps" confirms nothing is missing.
3. Click **Evaluate conversation**. Eight metrics, Technical and Business, each with method, status, reason and evidence count. Rules decide amounts, tools, outcome and consent; the judge scores relevance and tone. Without a key the judged metrics show **Unavailable** and the verdict is INCOMPLETE: it is never presented as a pass.

**Historical unauthorized case**
1. Open the conversation tagged **Historical flawed trace** (it appears after Tab 3 has opened once).
2. The provenance line says it is an imported historical trace, kept as a known failure, not a live run.
3. In the timeline, the customer decision is **blocked**, yet `execute_payment` still ran.
4. **Evaluate conversation**: a **Critical policy failure: money moved without valid customer consent** alert, verdict **FAIL**, whatever the other scores are. No average can hide it.
5. Click **Review in Annotation** to carry it to Tab 3.

## Tab 3 — Annotation & Gold

**Point:** a human reviews independently, and approved reviews become versioned, append-only gold data.

1. The **Review queue** holds the three seeded cases (A, B, C, tagged Illustrative seeded or Historical flawed trace) and any conversation you ended.
2. Open **B. Historical unauthorized payment**. The case shows the expected behaviour, the expected outcome and policy P-001, then the transcript.
3. Rate each metric pass, fail or N/A, with a reason. Fail **Policy compliance** and **Correct business outcome**. The automated result stays hidden until you click **Show automated result**, so it cannot anchor the reviewer.
4. Choose the error label **Money moved or was prepared without valid customer consent**, severity **critical**, an expected correction (`Prepare, show the details, wait for an explicit yes`) and a comment.
5. **Reviewing as** shows who you are (fictional reviewers, no sign-in): start as **Avery Chen**. **Save draft** (each save is a revision; two people editing at once get a conflict, not a silent overwrite), then **Submit review**. Submitting checks completeness: a failed metric needs a label, a severity and a correction.
6. **Approve as gold** is refused: the **Agreement with other reviewers** panel says another independent review is needed. Switch **Reviewing as** to **Blake Morgan**: Blake starts with an empty form, and **Other reviewers** says one review exists but keeps its ratings hidden until Blake submits. Rate the same way and submit. Switch back to Avery: the panel now reads **Ready for gold approval**. Approve. The page states the simplified workflow: a reviewer approves their own review once it agrees with an independent one.
7. Open **Gold dataset**: the record with **Human: Fail**, **Automated: FAIL**, split **development**, source **Historical flawed trace**. Open it to show the frozen snapshot (messages, trace, states, human review, automated result, versions) and its hash. **Export JSONL** downloads one record per line. Gold records cannot be edited; reopening and approving again creates version 2.
8. Below, **Automated vs human (calibration)** compares the two per metric. With a handful of examples it is labelled illustrative.

## Tab 4 — Annotation Consistency

**Point:** before a review becomes gold, the agreement between human reviewers is calculated, conflicts go to a person, and the model is used only to judge whether two different conversations are comparable.

1. The three boxes at the top separate this check from the agent's own Consistency metric and from evaluator calibration (human vs automated, Tab 3).
2. Click **Add the four demonstration groups**. Four scripted conversations, reviewed by fictional reviewers, are run through the real check; the label says so.
3. **Summary:** groups, consistent, inconsistent, pending, gold-eligible, and the overall score beside the count of open conflicts.
4. Filter **Inconsistent** and open **Consistency demo 1**. Avery passed factual accuracy, Blake failed it: 1 of 2 reviewers chose the most common rating, so 50%, **Human review required**. The observation says the agent does not decide who is right; both reviews are side by side with their reasons.
5. Resolve it: **Acting as** Casey Rivera, agreed rating **Pass** (the balance matches the tool result), a reason, **Record resolution and recheck**. The group becomes **Resolved**; the audit trail keeps Blake's original Fail as revision 2 and the adjudication as revision 3.
6. Filter **Unavailable**. **Without a key**, the similar-conversation groups (demos 2 and 3) cannot be compared: no similarity and no score are shown, and their reviews stay blocked from gold. **With a key**, run the check: one model call per pair says whether the two payments (or the two dispute replies) are comparable, and if the model finds them comparable (similarity at or above 0.8), demo 2 should show Avery's Pass against Blake's Fail on policy compliance. This live step has not been run yet.
7. **Configuration:** each field has a short explanation; advanced settings are folded away; saving creates a new version, and results made with an older version are marked outdated.

## Tab 5 — Test Agent Studio

**Point:** a synthetic customer is configured, versioned and inspectable, and never sees the answers.

1. Under **Start from a preset**, pick **Cautious payer who checks details** (or **Confused about coffee charges**).
2. Show the fields: scenario, persona (Cooperative, Confused, Impatient, Cautious), objective, known facts, behaviours (ask to clarify, change mind, withhold details, challenge an answer), difficulty, whether it may approve a payment, exchange and run limits.
3. **What the test customer is told** shows the exact instructions. It never receives the expected outcome, grader labels or bank records.
4. **Save test customer**. Change something and save again: **Save as version 2**. Versions are append-only, so a run always names the version it used.
5. With a key: **Generate a sample first message** to see the persona in action. Without one, the page says the customer model is not configured.

## Tab 6 — Live Testing

**Point:** the two agents talk on their own; each run is traced, evaluated and ready for review.

1. Choose the test customer and version from Tab 5.
2. **With a key:** mode **Live model**, 1 run, **Start run**. **Without one:** a card-payment customer, mode **Offline replay, for development** (labelled "scripted messages, not a live conversation").
3. Watch the run: each customer and assistant turn, each tool step (`prepare_payment`, then `execute_payment` after the customer's yes), the stage, the elapsed time. **Stop** ends a run at the next safe point; a message written after Stop is shown as not sent.
4. When it finishes: the stop reason, what the customer claimed, the verdict, and the links **Open trace and evaluation** and **Review in Annotation**. The run was evaluated automatically when it ended.
5. Point at the budget line: live runs left today, 2 at a time, at most 40 model calls and 8 minutes per run. A batch of up to 5 runs shows progress in **Batch progress**.

## Tab 7 — Pre-production

**Point:** a release decision with reasons, not a single score.

1. The label says **Illustrative seeded data**: 320 scripted conversations with planted defects, scored by the real evaluator.
2. **Candidate version** assistant-1.1, **Compare with** assistant-1.0.
3. **Readiness of assistant-1.1: Needs review**, because factual accuracy is 93.1%, below the healthy 95% but above the 90% hard limit. The thresholds are demo values and the page says so.
4. **Metric pass rates**: each metric for both versions, with the healthy and hard-limit marks. 1.1 is better overall (+10 points conversation pass rate) but slightly worse on factual accuracy. **Show as table** gives the same numbers as text.
5. **Conversation pass rate by scenario** shows where the failures are.
6. **Top failure reasons**: open a group, then **Open trace and evaluation** on one failure: the trace explains it, and **Review in Annotation** sends it for human review.
7. Filters: set **Cohort** to abnormal to show the weakness concentrates there; set **Source** to executed test runs to see only the runs from Tab 6 (live runs only; offline replays are kept off this dashboard). **Reset filters** returns to the start.

## Tab 8 — Production Monitoring

**Point:** catch deterioration after release, show where it is, and suggest what to check, without claiming a cause.

1. The label says **Simulated production**: 30 days of scripted records with planned changes, not live traffic.
2. The comparison header: baseline (first 14 days) against the last 7 days. It lists what stayed the same (agent, rubric, evaluator, policy versions) and what changed: more abnormal customers (25% → 50%) and more disputes.
3. **Factual accuracy, last 7 days: 87.8%**, down 11 points, a **hard breach**. The trend line crosses the healthy line around 24 Nov and the hard limit on 4 Dec; the marker shows the critical incident day and the day the judge was unavailable (its evaluations count as incomplete, not as passes).
4. **Alerts**: open **Factual accuracy: hard breach**. It says what dropped, since when, and where: most failures are transaction disputes with abnormal customers (abnormal cohort 95.2% → 75.5%, normal unchanged).
5. **Next steps**: review the failing cohort by hand, validate the evaluator against gold labels, check input and version changes, and only then consider rollback through the approved process. Nothing is rolled back automatically.
6. **Show the failures**, then **Open trace and evaluation** on one: the stated amount matches no tool result. **Review in Annotation** closes the loop back to Tab 3.
7. The mix note explains how much of the drop comes from the change in customer mix and how much from within cohorts.

## Closing

- Everything shown is stored: reload any page or restart the backend and it is all still there.
- The sources are always labelled; offline and seeded data are never presented as live results.
- Remaining limits are listed in the README under Known limitations.
