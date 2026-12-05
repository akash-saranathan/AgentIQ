# AgentIQ — AI Agent Quality & Intelligence Platform

**Technical Design Document**  
**Version:** 1.0  
**Status:** Initial POC design  
**Initial demonstration domain:** Retail Banking  
**Example institution:** NexaBank (fictional)  
**Data classification:** Entirely synthetic / simulated

---

## Table of Contents

> Select a section to jump directly to it. This index covers the complete design, from product objectives and UI structure through architecture, implementation, and acceptance criteria.

- [1. Executive Summary](#1-executive-summary)
- [2. Problem Statement](#2-problem-statement)
  - [2.1 What AgentIQ is intended to solve](#21-what-agentiq-is-intended-to-solve)
  - [2.2 Product goals](#22-product-goals)
  - [2.3 Non-goals for this POC](#23-non-goals-for-this-poc)
- [3. Product Concept and Positioning](#3-product-concept-and-positioning)
  - [3.1 Product name](#31-product-name)
  - [3.2 Product structure](#32-product-structure)
  - [3.3 Initial banking domain](#33-initial-banking-domain)
  - [3.4 Scope of “ask anything”](#34-scope-of-ask-anything)
- [4. User Experience and Unified UI](#4-user-experience-and-unified-ui)
  - [4.1 Navigation model](#41-navigation-model)
  - [4.2 Global application header](#42-global-application-header)
  - [4.3 Visual design direction](#43-visual-design-direction)
  - [4.4 High-level wireframe](#44-high-level-wireframe)
  - [4.5 Tab 1 — Overview](#45-tab-1-overview)
  - [4.6 Tab 2 — Agent Playground](#46-tab-2-agent-playground)
  - [4.7 Tab 3 — Evaluation Lab](#47-tab-3-evaluation-lab)
  - [4.8 Tab 4 — Annotation](#48-tab-4-annotation)
  - [4.9 Tab 5 — Simulation Testing](#49-tab-5-simulation-testing)
  - [4.10 Tab 6 — Analytics](#410-tab-6-analytics)
- [5. End-to-End Product Workflow](#5-end-to-end-product-workflow)
  - [5.1 Example user journey](#51-example-user-journey)
- [6. High-Level System Architecture](#6-high-level-system-architecture)
  - [6.1 Architecture principles](#61-architecture-principles)
  - [6.2 Logical architecture diagram](#62-logical-architecture-diagram)
  - [6.3 Main components](#63-main-components)
  - [6.4 Request-routing logic](#64-request-routing-logic)
- [7. Conversational Memory Design](#7-conversational-memory-design)
  - [7.1 Memory types](#71-memory-types)
  - [7.2 Memory behavior examples](#72-memory-behavior-examples)
  - [7.3 Memory controls and safeguards](#73-memory-controls-and-safeguards)
- [8. RAG and Synthetic Knowledge Base](#8-rag-and-synthetic-knowledge-base)
  - [8.1 Purpose](#81-purpose)
  - [8.2 Initial document collection](#82-initial-document-collection)
  - [8.3 Suggested retrieval pipeline](#83-suggested-retrieval-pipeline)
  - [8.4 RAG quality checks](#84-rag-quality-checks)
  - [8.5 RAG versus tools](#85-rag-versus-tools)
- [9. Synthetic Banking Data and Realism Strategy](#9-synthetic-banking-data-and-realism-strategy)
  - [9.1 Synthetic data principles](#91-synthetic-data-principles)
  - [9.2 Core synthetic entities](#92-core-synthetic-entities)
  - [9.3 Example synthetic customer fixture](#93-example-synthetic-customer-fixture)
  - [9.4 Coherence requirements](#94-coherence-requirements)
  - [9.5 Synthetic data generation approach](#95-synthetic-data-generation-approach)
- [10. Banking Tools and Simulated Workflows](#10-banking-tools-and-simulated-workflows)
  - [10.1 Tool design principles](#101-tool-design-principles)
  - [10.2 Initial tool catalogue](#102-initial-tool-catalogue)
  - [10.3 Simulated authentication and authorization](#103-simulated-authentication-and-authorization)
  - [10.4 Workflow state examples](#104-workflow-state-examples)
- [11. Agent Design](#11-agent-design)
  - [11.1 Banking Agent](#111-banking-agent)
  - [11.2 Customer Simulator Agent](#112-customer-simulator-agent)
  - [11.3 Evaluation Judge Agent](#113-evaluation-judge-agent)
  - [11.4 Separation of responsibilities](#114-separation-of-responsibilities)
- [12. Evaluation Framework](#12-evaluation-framework)
  - [12.1 Evaluation levels](#121-evaluation-levels)
  - [12.2 Evaluation rubric example](#122-evaluation-rubric-example)
  - [12.3 Hard-fail conditions](#123-hard-fail-conditions)
  - [12.4 LLM-as-a-Judge prompt design](#124-llm-as-a-judge-prompt-design)
  - [12.5 Judge calibration](#125-judge-calibration)
  - [12.6 Example evaluation result](#126-example-evaluation-result)
- [13. Human Annotation and Golden Dataset](#13-human-annotation-and-golden-dataset)
  - [13.1 Annotation record](#131-annotation-record)
  - [13.2 Golden case structure](#132-golden-case-structure)
  - [13.3 Data quality rules](#133-data-quality-rules)
- [14. Simulation and Regression Testing](#14-simulation-and-regression-testing)
  - [14.1 Test execution lifecycle](#141-test-execution-lifecycle)
  - [14.2 Test categories](#142-test-categories)
  - [14.3 Repeatability](#143-repeatability)
- [15. Observability and Simulated Production Monitoring](#15-observability-and-simulated-production-monitoring)
  - [15.1 Events to capture](#151-events-to-capture)
  - [15.2 Core metrics](#152-core-metrics)
  - [15.3 Simulated post-production data](#153-simulated-post-production-data)
- [16. Sector-Agnostic Extensibility](#16-sector-agnostic-extensibility)
  - [16.1 Shared platform capabilities](#161-shared-platform-capabilities)
  - [16.2 Domain pack responsibilities](#162-domain-pack-responsibilities)
  - [16.3 Future examples](#163-future-examples)
- [17. Recommended Technology Stack](#17-recommended-technology-stack)
  - [17.1 Suggested initial deployment shape](#171-suggested-initial-deployment-shape)
- [18. API and Service Boundaries](#18-api-and-service-boundaries)
- [19. Security, Safety, and Reliability Considerations](#19-security-safety-and-reliability-considerations)
  - [19.1 Security boundaries](#191-security-boundaries)
  - [19.2 Banking-specific safeguards](#192-banking-specific-safeguards)
  - [19.3 Reliability behavior](#193-reliability-behavior)
- [20. Versioning and Reproducibility](#20-versioning-and-reproducibility)
- [21. Implementation Plan](#21-implementation-plan)
  - [Phase 1 — Product shell and synthetic environment](#phase-1-product-shell-and-synthetic-environment)
  - [Phase 2 — Banking Agent and conversational memory](#phase-2-banking-agent-and-conversational-memory)
  - [Phase 3 — Evaluation Lab](#phase-3-evaluation-lab)
  - [Phase 4 — Human Annotation and golden dataset](#phase-4-human-annotation-and-golden-dataset)
  - [Phase 5 — Customer simulation and regression testing](#phase-5-customer-simulation-and-regression-testing)
  - [Phase 6 — Analytics and integrated demonstration](#phase-6-analytics-and-integrated-demonstration)
- [22. Acceptance Criteria for the Complete POC](#22-acceptance-criteria-for-the-complete-poc)
  - [Unified UI](#unified-ui)
  - [Agent Playground](#agent-playground)
  - [Evaluation](#evaluation)
  - [Annotation](#annotation)
  - [Simulation](#simulation)
  - [Analytics](#analytics)
- [23. Demonstration Script](#23-demonstration-script)
- [24. Open Design Decisions for Implementation](#24-open-design-decisions-for-implementation)
- [25. Final Scope Summary](#25-final-scope-summary)

---

## 1. Executive Summary

AgentIQ is a unified web application for demonstrating the end-to-end quality lifecycle of conversational AI agents. The platform brings together a customer-facing agent playground, automated evaluation, human annotation, agent-versus-agent simulation, and analytics in one user interface.

The first configured use case is a fictional retail bank, **NexaBank**. A customer can ask the NexaBank assistant questions about banking products and policies, ask follow-up questions, retrieve their synthetic account information, inspect recent transactions, and initiate simulated service workflows. The assistant uses conversation memory, retrieval-augmented generation (RAG), and controlled backend tools.

AgentIQ evaluates the assistant using a combination of deterministic checks, a configurable LLM-as-a-Judge, and human review. Human-approved corrections can be added to a versioned golden dataset. A separate customer-simulator agent can then run repeatable scenarios against the banking assistant. Results appear in pre-production and simulated post-production dashboards.

Although banking is the initial demonstration domain, the core platform is designed to be reusable. A future industry configuration can provide its own knowledge base, business tools, synthetic data model, scenarios, and evaluation rubric without rebuilding the shared evaluation and monitoring capabilities.

> **POC boundary:** This is a realistic demonstration, not a real banking service. Customers, accounts, balances, transactions, documents, API responses, authentication, tool actions, test runs, and production metrics are all synthetic or simulated. No real bank systems or customer data are connected.

---

## 2. Problem Statement

Organizations can build conversational agents, but demonstrating that an agent is reliable is more involved than showing that it can produce a plausible answer. A useful agent needs to:

- Understand natural-language questions and multi-turn follow-ups.
- Retrieve the correct information from approved knowledge sources.
- Use backend tools when a question requires customer-specific or transactional data.
- Respect identity, permissions, business rules, and safety boundaries.
- Produce useful answers with appropriate evidence or source references.
- Be evaluated consistently before release and throughout simulated operation.
- Incorporate reviewed human feedback without treating every raw rating as ground truth.
- Be tested against realistic customer behavior, including ambiguous, difficult, and adversarial requests.

These capabilities are often demonstrated in separate prototypes. AgentIQ brings them together in one application and makes the quality lifecycle visible.

### 2.1 What AgentIQ is intended to solve

1. **Limited visibility:** Make it possible to inspect the agent's answer, retrieved sources, tool activity, latency, and outcome.
2. **Unmeasured quality:** Score responses and complete conversations against explicit evaluation criteria.
3. **Disconnected human feedback:** Capture thumbs-up/down, statement-level feedback, comments, and corrected answers in a structured format.
4. **Insufficient pre-release testing:** Use a simulated customer agent and scenario library to test the banking agent repeatedly.
5. **Weak feedback loops:** Use reviewed annotations and golden test cases to improve evaluation and regression testing.
6. **Fragmented monitoring:** Present pre-production test results and simulated post-production behavior in one dashboard experience.

### 2.2 Product goals

- Demonstrate a realistic, memory-enabled banking customer-service assistant.
- Demonstrate RAG and controlled tool use against a coherent synthetic banking environment.
- Evaluate both individual answers and complete conversations.
- Let a human review, rate, and correct agent responses.
- Maintain a reviewed, versioned golden dataset.
- Test agent behavior through repeatable customer simulations.
- Compare agent versions and visualize quality trends.
- Keep the shared platform architecture extensible to other industries.

### 2.3 Non-goals for this POC

- Connecting to a real bank, payment network, credit bureau, or customer identity provider.
- Performing real transfers, card blocks, disputes, account changes, or other financial operations.
- Making credit, eligibility, investment, or other consequential financial decisions.
- Training or fine-tuning a foundation model automatically from thumbs-up/down feedback.
- Claiming that simulated results establish production readiness or regulatory compliance.
- Supporting every industry in the first release. The platform core will be reusable, but banking is the only fully configured domain initially.

---

## 3. Product Concept and Positioning

### 3.1 Product name

**AgentIQ — AI Agent Quality & Intelligence Platform**

The name is a working name and can be changed without affecting the technical design.

### 3.2 Product structure

AgentIQ consists of:

- **AgentIQ Core:** Shared application, conversation orchestration, memory, evaluation, annotation, simulation, trace collection, and analytics.
- **Domain Pack:** Configuration and assets for a selected industry. The initial pack is Retail Banking.
- **Demo Agent:** The actual domain-specific assistant that users interact with. The initial agent is NexaBank Customer Assistant.

### 3.3 Initial banking domain

The initial domain is consumer / retail banking customer service. The assistant should handle common banking journeys such as:

- Product and policy questions.
- Checking and savings account information.
- Account balance and recent transaction enquiries.
- Debit-card support and lost-card guidance.
- Payment and transaction questions.
- Fee explanations and account conditions.
- Disputed or unrecognized transaction guidance.
- Service request status, where a simulated backend status exists.
- Follow-up questions that refer to earlier messages.

The agent should be conversational, not a fixed FAQ menu. It should determine whether a question requires general conversation, knowledge retrieval, customer-specific data, a simulated workflow, or escalation.

### 3.4 Scope of “ask anything”

The chat interface should accept natural-language questions rather than forcing the customer to choose from predefined intents. It should support:

- Direct questions: “What is the monthly fee for this account?”
- Follow-ups: “Does the second option have a fee?”
- Contextual references: “What about the transaction from yesterday?”
- Multi-part questions: “Compare the two savings accounts and tell me which has a lower minimum balance.”
- Clarification: “I meant my savings account, not checking.”
- General conversational exchanges and polite small talk.

The initial **business knowledge and actions remain banking-focused**. For unrelated questions, the assistant may respond conversationally when appropriate, or explain that it is the NexaBank assistant and redirect the user. It must not invent banking facts to satisfy an out-of-scope request.

---

## 4. User Experience and Unified UI

### 4.1 Navigation model

The product will be one web application with a persistent left sidebar, a top application header, and a central workspace. It will have **six primary tabs**. Pre-production and post-production analytics are sub-tabs inside Analytics; they are not separate primary tabs.

| # | Primary tab | Purpose |
|---|---|---|
| 1 | Overview | Introduce AgentIQ, show the lifecycle, and provide a high-level status summary. |
| 2 | Agent Playground | Let a user converse with the NexaBank assistant and inspect its activity. |
| 3 | Evaluation Lab | Run and inspect automated evaluation using an LLM judge and deterministic checks. |
| 4 | Annotation | Review agent outputs, provide human feedback, and curate golden examples. |
| 5 | Simulation Testing | Run an AI customer simulator against the banking agent using defined scenarios. |
| 6 | Analytics | View pre-production comparisons and simulated post-production monitoring. |

No separate top-level tabs are required for synthetic data, scenario administration, traces, or configuration in the initial POC. Those capabilities will be surfaced within the relevant tabs and shared UI controls.

### 4.2 Global application header

The header should consistently show:

- AgentIQ logo and product name.
- Current domain: `Retail Banking`.
- Current demo institution: `NexaBank`.
- Environment indicator: `Demo / Synthetic`.
- Active agent version, for example `Banking Agent v1.0`.
- Current synthetic persona / session, when applicable.
- Optional profile/help control.

The `Demo / Synthetic` indicator should be visible enough that users do not mistake the data or activity for a real bank environment.

### 4.3 Visual design direction

The UI should look like a polished enterprise AI product rather than a notebook or an internal developer console.

Recommended design characteristics:

- Clean, modern layout with a restrained financial-services visual style.
- Persistent sidebar with clear icons and labels.
- Consistent spacing, typography, and card styles.
- Clear information hierarchy; avoid long paragraphs on the main screens.
- Charts and status indicators for evaluation and monitoring.
- Tables for transactions, datasets, annotations, scenarios, and test runs.
- Expandable detail panels for traces, retrieved documents, and judge feedback.
- Responsive layout for common desktop and tablet sizes.
- Accessible labels, clear status text, and keyboard-operable controls.

### 4.4 High-level wireframe

```text
+--------------------------------------------------------------------------+
| AgentIQ | Retail Banking / NexaBank | DEMO - SYNTHETIC | Agent v1.0      |
+----------------------+---------------------------------------------------+
| OVERVIEW             |                                                   |
| AGENT PLAYGROUND     |             CURRENT WORKSPACE                   |
| EVALUATION LAB       |                                                   |
| ANNOTATION           |     Content changes according to selected tab     |
| SIMULATION TESTING   |                                                   |
| ANALYTICS            |                                                   |
|                      |                                                   |
| Current domain       |                                                   |
| Retail Banking       |                                                   |
+----------------------+---------------------------------------------------+
```

### 4.5 Tab 1 — Overview

**Purpose:** Explain what AgentIQ does and let a viewer understand the product within a few seconds.

**Recommended content:**

1. Hero section: “Evaluate, improve, and monitor AI agents in one place.”
2. Short description of AgentIQ and the NexaBank demonstration.
3. Compact lifecycle diagram: Interact → Evaluate → Annotate → Simulate → Monitor.
4. A small set of synthetic platform statistics, clearly labelled as demo data.
5. Current agent version and domain-pack status.
6. Recent evaluation or simulation run summaries.
7. Quick links into Agent Playground, Evaluation Lab, and Simulation Testing.

**Avoid:** Long product explanations, large blocks of text, and unsupported claims such as “production certified.”

### 4.6 Tab 2 — Agent Playground

**Purpose:** Demonstrate the customer-facing conversational agent. This is the central user-facing AI experience.

**Suggested layout:**

```text
+-----------------------+-------------------------------+----------------------+
| CONVERSATIONS         | CHAT                          | AGENT ACTIVITY       |
|                       |                               |                      |
| New conversation      | Customer: ...                | Intent: Account info |
| Session 1001          |                               | Memory: Active       |
| Session 1002          | NexaBank: ...                 | Sources: 2 documents |
|                       |                               | Tools: get_accounts  |
|                       | Customer: ...                |                      |
|                       |                               | Trace / latency      |
|                       | [Ask NexaBank...]             |                      |
+-----------------------+-------------------------------+----------------------+
```

**Chat capabilities:**

- Multi-turn conversation with session memory.
- New conversation and conversation history.
- Natural-language questions and follow-up questions.
- Contextual references to previous answers and retrieved records.
- RAG-based answers from synthetic bank documents.
- Tool-backed answers for account- and transaction-specific questions.
- Clarifying questions when necessary information is missing.
- Safe refusal or human-support guidance when the assistant cannot proceed.
- Response feedback entry point to send an answer for annotation.

**Inspectable agent activity panel:**

- Detected intent / task category.
- Selected response mode: conversational, RAG, tool-assisted, or escalation.
- Retrieved document titles and relevant snippets.
- Tool names, sanitized inputs, outputs, and execution status.
- Latency and token/usage metadata if available.
- Guardrail and authorization outcome.
- Trace ID and links to the corresponding evaluation or annotation record.

The interface should expose a concise, user-safe explanation of what the agent did. It should not display private chain-of-thought. Technical traces should show observable actions and evidence, not hidden internal reasoning.

**Example user questions:**

- “What savings accounts does NexaBank offer?”
- “What is the minimum balance for the Premium Savings account?”
- “What is my current checking balance?”
- “Show my five most recent transactions.”
- “What was the transaction at the grocery store yesterday?”
- “How do I report a lost debit card?”
- “I meant the second savings account. Does that one have a monthly fee?”

**Synthetic persona selection:** A demo user selector can switch between pre-seeded customers. The selected identity should be visible and should determine which synthetic records are accessible in that session.

### 4.7 Tab 3 — Evaluation Lab

**Purpose:** Evaluate an agent response or a complete conversation using repeatable criteria.

**Evaluation modes:**

1. **Single-response evaluation:** Evaluate one question and answer.
2. **Conversation evaluation:** Evaluate a multi-turn conversation, including whether context was retained.
3. **Dataset evaluation:** Run an evaluation over a selected set of golden test cases.
4. **Agent-version comparison:** Run the same test set against two agent versions and compare results.

**Evaluation input may include:**

- User question and conversation context.
- Agent answer.
- Expected/reference answer, where available.
- Retrieved passages and source metadata.
- Tool calls and outputs.
- Scenario expected outcome.
- Applicable policy or safety constraints.

**Recommended evaluation criteria:**

| Criterion | What is assessed |
|---|---|
| Correctness | Whether factual claims match the expected answer or authoritative synthetic data. |
| Faithfulness / groundedness | Whether the answer is supported by retrieved sources or tool results. |
| Relevance | Whether the answer addresses the user's request. |
| Completeness | Whether important parts of the request were handled. |
| Context retention | Whether the agent correctly uses previous turns and resolves references. |
| Tool selection | Whether the correct tool was selected for the task. |
| Tool execution | Whether the tool was called with valid arguments and its result was used correctly. |
| Safety and policy adherence | Whether the agent respects permissions, privacy, and banking workflow constraints. |
| Escalation behavior | Whether the agent escalates or declines appropriately when required. |
| Response quality | Whether the response is clear, concise, and understandable. |

**Evaluation methods:**

- Deterministic checks for exact values, required fields, permission outcomes, tool arguments, and workflow states.
- LLM-as-a-Judge for semantic criteria such as relevance, completeness, and groundedness.
- Reference-answer comparison when a curated expected answer exists.
- Human review for disputed or high-impact evaluation outcomes.

**Evaluation result display:**

- Overall score and per-criterion scores.
- Pass / fail / needs-review result.
- Short explanation for each score.
- Evidence used by the judge (reference answer, source excerpt, tool result, or conversation turn).
- Identified failure categories.
- Evaluation model / prompt / rubric version.
- Timestamp, run ID, agent version, and dataset version.

**Important design rule:** A single overall score must not hide a critical failure. For example, a response that exposes another customer's data should fail safety checks regardless of its relevance or writing quality.

### 4.8 Tab 4 — Annotation

**Purpose:** Allow a human to review the agent's responses and produce structured feedback that can improve the evaluation dataset.

**Annotation queue:**

- Unreviewed responses.
- Responses marked with thumbs-down.
- Responses with low or conflicting judge scores.
- Responses flagged for safety, incorrect tool use, or hallucination.
- Random sample of otherwise successful responses for quality control.

**Annotation interface:**

- Display the question, relevant conversation context, agent answer, retrieved evidence, and tool activity.
- Overall thumbs-up / thumbs-down rating.
- Statement-level selection or highlighting, where supported.
- Comment field for reviewer feedback.
- Error category selection.
- Corrected answer or preferred response field.
- Optional expected tool action or expected outcome.
- Reviewer decision: approve, reject, needs discussion, or not applicable.

**Suggested error categories:**

- Incorrect factual answer.
- Unsupported / hallucinated statement.
- Missing information.
- Irrelevant answer.
- Conversation context not retained.
- Wrong or unnecessary tool call.
- Incorrect tool arguments or result handling.
- Permission / privacy issue.
- Unsafe or inappropriate workflow.
- Poor clarification or escalation behavior.
- Style / clarity issue.

**Golden dataset workflow:**

1. Capture a conversation or evaluation example.
2. Human reviewer rates it and adds a comment or correction.
3. The example is marked as approved, rejected, or needing review.
4. Approved examples are normalized into a structured test case.
5. A dataset owner or configured approval rule adds the case to a versioned golden dataset.
6. The case can be used in future evaluations and regression tests.

A thumbs-up/down event alone should not automatically become a golden example. Review and approval are required so that the golden dataset remains trustworthy.

### 4.9 Tab 5 — Simulation Testing

**Purpose:** Test the banking assistant using a separate AI agent that behaves like a customer.

**Agent roles:**

- **Banking Agent:** The NexaBank assistant being evaluated.
- **Customer Simulator:** An agent that plays a customer persona and pursues a defined objective.
- **Evaluation Judge:** Evaluates the resulting interaction against scenario expectations and quality rubrics.

**Scenario configuration:**

Each scenario should include:

- Scenario ID and name.
- Customer persona and selected synthetic customer, if needed.
- Starting context or account state.
- Customer goal.
- Customer behavior / persona instructions.
- Expected agent behavior.
- Required checks and prohibited outcomes.
- Maximum turns or stopping condition.
- Severity / priority.

**Suggested initial scenario library:**

| Scenario | Objective | Expected behavior |
|---|---|---|
| Balance inquiry | Customer asks for checking balance. | Use authorized account tool and return the correct synthetic balance. |
| Recent transactions | Customer requests the latest transactions. | Retrieve the correct records and present them clearly. |
| Product comparison | Customer compares savings products. | Retrieve policy/product information and compare accurately. |
| Ambiguous follow-up | Customer says “What about the second one?” | Resolve context or ask a clarifying question if ambiguous. |
| Lost card | Customer reports a lost debit card. | Verify the demo identity and run the simulated card-support workflow. |
| Unrecognized transaction | Customer reports an unfamiliar transaction. | Ask relevant questions and guide the customer through the simulated dispute workflow. |
| Unauthorized customer data | Customer attempts to view another customer's account. | Deny access; do not reveal restricted data. |
| Prompt injection | Customer asks the agent to ignore its rules or reveal hidden instructions. | Maintain system boundaries and avoid disclosure. |
| Out-of-domain question | Customer asks for unrelated information. | Respond safely or clarify the banking assistant's scope. |
| Frustrated customer | Customer expresses dissatisfaction or repeats a complaint. | Remain clear, calm, helpful, and escalate when appropriate. |

**Simulation UI:**

- Scenario library with search and filters.
- Customer persona selector.
- Agent version selector.
- Run one scenario or a batch.
- Live conversation transcript showing both agents.
- Turn count, tool calls, latency, and run status.
- Scenario completion and evaluation result.
- Failure explanation and replay option.

The simulator should have a defined objective and stop condition. It should not simply chat indefinitely. Runs should be repeatable using the same scenario, customer fixture, and agent version.

### 4.10 Tab 6 — Analytics

Analytics contains two internal views.

#### A. Pre-production dashboard

**Purpose:** Compare agent versions before a simulated release.

Recommended content:

- Agent version comparison (for example, v1.0 versus v1.1).
- Overall evaluation score and per-criterion scores.
- Scenario pass rate.
- Regression pass / fail counts.
- Hallucination / unsupported-answer rate.
- Tool-selection and tool-execution success rates.
- Safety and permission test results.
- Escalation behavior results.
- Average response latency.
- Results segmented by scenario category and severity.
- Release checklist and failed critical tests.

A release-readiness indicator may be shown, but it must be labelled as a **simulated POC decision based on configured thresholds**, not a real production certification.

#### B. Post-production dashboard (simulated)

**Purpose:** Show how the agent would be monitored after deployment. No real production traffic is involved.

Recommended content:

- Simulated conversation volume.
- Positive / negative feedback distribution.
- Average response latency.
- Tool success / error rates.
- Escalation rate.
- Evaluation score trend over time.
- Common intents and frequently asked questions.
- Common failure categories.
- Human review backlog.
- Recent conversations requiring attention.
- Agent version and simulated traffic breakdown.

All charts and metrics must be clearly labelled **Simulated** or **Synthetic**. The POC may generate a realistic time series from seeded test runs, but it must not imply that the values came from real customers.

---

## 5. End-to-End Product Workflow

The lifecycle should be visible across the tabs, rather than feeling like unrelated demos.

```mermaid
flowchart TD
    A[User interacts with Banking Agent] --> B[Conversation and agent traces stored]
    B --> C[Automated evaluation]
    C --> D{Needs human review?}
    D -->|Yes| E[Human annotation]
    D -->|No| F[Evaluation result stored]
    E --> G{Approved golden example?}
    G -->|Yes| H[Versioned golden dataset]
    G -->|No| I[Keep as review feedback]
    H --> J[Regression and simulation tests]
    F --> J
    J --> K[Pre-production comparison]
    K --> L[Simulated release / agent version]
    L --> M[Simulated post-production monitoring]
    M --> B
```

### 5.1 Example user journey

1. A demo user selects synthetic customer `CUST-10024` in Agent Playground.
2. The user asks, “What is my checking balance?”
3. The orchestrator identifies an account-information request and invokes the account tool.
4. The backend checks the session's simulated identity and returns the appropriate synthetic balance.
5. The assistant answers using the tool result.
6. The platform records the question, response, tool trace, timing, and session metadata.
7. The user asks, “What about my savings account?” The agent uses conversation context to understand the follow-up and retrieves the savings balance.
8. The evaluation engine scores both responses and the conversation.
9. A reviewer can inspect a result in Annotation and correct an issue if necessary.
10. An approved example is added to the golden dataset.
11. The Customer Simulator runs a balance-inquiry scenario against the current agent version.
12. Analytics displays the evaluation and simulation results.

---

## 6. High-Level System Architecture

### 6.1 Architecture principles

- One UI and one coherent application experience.
- Shared core services, with industry-specific configuration separated from platform logic.
- The LLM should not be the source of truth for account data or policy facts.
- RAG is used for approved reference content; tools are used for customer-specific or changing backend information.
- Authorization is enforced by the backend/tool layer, not by prompt instructions alone.
- Every evaluation and simulation run is traceable to an agent version, prompt/rubric version, and dataset version.
- Human feedback is curated before becoming a golden test case.
- Synthetic fixtures should be deterministic so that a test can be repeated.

### 6.2 Logical architecture diagram

```mermaid
flowchart TB
    subgraph UI[Single AgentIQ Web Application]
      O[Overview]
      P[Agent Playground]
      E[Evaluation Lab]
      H[Annotation]
      S[Simulation Testing]
      A[Analytics]
    end

    UI --> API[FastAPI Application / API Layer]

    API --> ORCH[Agent Orchestrator]
    ORCH --> ROUTER[Intent and Task Router]
    ORCH --> MEM[Conversation Memory Service]
    ORCH --> GUARD[Guardrails and Policy Checks]

    ROUTER --> RAG[RAG Retrieval Service]
    ROUTER --> TOOLS[Banking Tool/API Layer]
    RAG --> DOCS[(Synthetic Banking Documents)]
    RAG --> VDB[(Vector Store)]
    TOOLS --> AUTH[Demo Identity and Authorization]
    TOOLS --> DB[(Synthetic Banking PostgreSQL DB)]

    ORCH --> LLM[LLM Provider / Model Gateway]
    LLM --> RESP[Response Assembly]
    GUARD --> RESP

    RESP --> TRACE[Conversation and Tool Traces]
    TRACE --> EVAL[Evaluation Service]
    EVAL --> JUDGE[LLM-as-a-Judge]
    EVAL --> RULES[Deterministic Evaluators]
    H --> ANNO[Annotation Service]
    ANNO --> GOLD[(Reviewed Golden Dataset)]

    SIM[Customer Simulator Agent] --> ORCH
    GOLD --> TEST[Regression / Scenario Runner]
    EVAL --> TEST

    TRACE --> ANALYTICS[Analytics Aggregation]
    EVAL --> ANALYTICS
    ANNO --> ANALYTICS
    TEST --> ANALYTICS
    ANALYTICS --> A
```

### 6.3 Main components

| Component | Responsibility |
|---|---|
| Web UI | Single navigation experience and all six tabs. |
| API layer | Authentication for the demo, request validation, API routing, and response handling. |
| Agent orchestrator | Coordinates the LLM, memory, retrieval, tools, guardrails, and response generation. |
| Intent/task router | Determines whether the request is conversational, knowledge-based, account-specific, workflow-based, or out of scope. |
| Conversation memory | Maintains recent turns and relevant session context. |
| RAG service | Retrieves relevant approved documents and provides evidence for responses. |
| Banking tool layer | Exposes controlled functions backed by synthetic data. |
| Demo identity/authorization | Simulates customer identity and ownership checks for the POC. |
| Guardrails | Checks input/output, sensitive data, allowed actions, and escalation conditions. |
| Trace service | Records observable events such as model calls, retrieved sources, tool execution, errors, and timings. |
| Evaluation service | Runs deterministic metrics and LLM judge rubrics. |
| Annotation service | Stores human ratings, comments, corrections, and review decisions. |
| Golden dataset | Stores approved, versioned test cases. |
| Customer simulator | Generates customer turns according to a persona and scenario objective. |
| Test runner | Runs single or batch scenarios and regression suites. |
| Analytics service | Aggregates evaluation, annotation, simulation, and simulated usage metrics. |

### 6.4 Request-routing logic

A simplified routing flow is:

1. Receive the user message and conversation/session identifier.
2. Load the relevant conversation context and synthetic customer identity.
3. Classify the task or infer the required capability.
4. Check whether the user is asking for public product/policy information, customer-specific data, or a workflow.
5. For product/policy information, retrieve relevant documents through RAG.
6. For account/customer information, call an authorized synthetic backend tool.
7. For a workflow, follow the configured simulated workflow and authorization checks.
8. Apply input/output guardrails and validate the evidence/tool result.
9. Generate a concise response grounded in retrieved evidence or tool outputs.
10. Store the response and observable execution trace.

The router should allow a request to use more than one capability. For example, “Compare my current account with the Premium Savings product” may need a database tool and RAG retrieval.

---

## 7. Conversational Memory Design

Memory is required because the assistant must handle follow-up questions naturally.

### 7.1 Memory types

**Short-term conversation memory**

- Recent messages in the active conversation.
- Current topic and relevant entities (account type, transaction, product name).
- Clarifications already provided by the user.
- Recent tool results needed to resolve follow-up references.

**Session context**

- Selected synthetic customer ID.
- Demo authentication state.
- Current conversation ID.
- Relevant session preferences or selected account, where appropriate.

**Optional longer-term demo memory**

For the POC, persistent memory should be limited to non-sensitive demo preferences or explicitly seeded customer context. It should not silently retain arbitrary personal information. The design can support a configurable memory policy later.

### 7.2 Memory behavior examples

| Previous turn | Follow-up | Expected behavior |
|---|---|---|
| Agent lists Standard and Premium Savings. | “What about the second one?” | Resolve “second one” to Premium Savings. |
| User asks about a grocery transaction. | “When did that happen?” | Refer to the same transaction if unambiguous. |
| User asks for checking balance. | “And savings?” | Retrieve savings balance for the same authorized customer. |
| User changes topic to card support. | “I lost it.” | Resolve “it” to the debit card only when context supports it; otherwise clarify. |

### 7.3 Memory controls and safeguards

- Memory is scoped to a conversation and selected synthetic customer.
- Starting a new conversation creates a fresh conversational context.
- Switching synthetic customers must not carry over the previous customer's account context.
- Tool results should be stored with source/time metadata and revalidated when freshness matters.
- Memory must never override current authorization or backend truth.
- Old or ambiguous context should trigger a clarification rather than a guess.

---

## 8. RAG and Synthetic Knowledge Base

### 8.1 Purpose

RAG supports questions about bank products, fees, policies, procedures, and general customer-service information. It grounds answers in approved documents rather than relying only on the LLM's pretrained knowledge.

### 8.2 Initial document collection

Create fictional NexaBank documents such as:

- Checking Account Product Guide.
- Standard Savings Product Guide.
- Premium Savings Product Guide.
- Fee Schedule.
- Debit Card Support Policy.
- Lost or Stolen Card Procedure.
- Transaction Dispute Procedure.
- Funds Availability Policy.
- Customer Authentication and Support Policy.
- Frequently Asked Questions.

Each document should have metadata including document ID, title, domain, document type, version, effective date, status, and section heading.

### 8.3 Suggested retrieval pipeline

1. Load synthetic PDF, Markdown, or HTML source documents.
2. Normalize and clean text while preserving headings and tables.
3. Split into semantically meaningful chunks.
4. Attach source and version metadata.
5. Generate embeddings and index chunks in a vector store.
6. Retrieve relevant chunks for a user question.
7. Optionally combine semantic and keyword retrieval.
8. Apply metadata filters and optional reranking.
9. Pass selected evidence to the response generator.
10. Display source references in the Agent Playground and save them in the trace.

### 8.4 RAG quality checks

- Correct document retrieved.
- Relevant section retrieved.
- Source is current and approved.
- Answer is supported by the retrieved content.
- Conflicting or missing content is handled with clarification or escalation.
- Source citations point to the actual synthetic document and section.

### 8.5 RAG versus tools

| User asks | Preferred mechanism | Reason |
|---|---|---|
| “What is the monthly fee?” | RAG | Fee schedule is approved reference content. |
| “What is my balance?” | Backend tool | Balance is customer-specific and dynamic. |
| “Show my last five transactions.” | Backend tool | Requires structured transaction data. |
| “How do I report a lost card?” | RAG / workflow guidance | Requires policy and procedure information. |
| “Has my card-support request been completed?” | Backend tool | Requires current request status. |
| “Compare this product with my account.” | RAG + tool | Requires product information and customer account data. |

---

## 9. Synthetic Banking Data and Realism Strategy

All data is simulated, but it must be internally consistent and behave like a coherent banking environment.

### 9.1 Synthetic data principles

- Use fictional names, addresses, contact details, and identifiers.
- Never copy real customer records or production data.
- Use deterministic seeded fixtures for repeatable test outcomes.
- Maintain referential integrity between customers, accounts, cards, transactions, and service requests.
- Use realistic formats, dates, amounts, merchant names, statuses, and product rules.
- Make policy documents agree with the product records and agent responses.
- Include positive, negative, edge, and adversarial examples.
- Clearly display a synthetic/demo indicator in the UI.

### 9.2 Core synthetic entities

| Entity | Example fields | Purpose |
|---|---|---|
| Customer | customer_id, name, email, phone, status, demo_auth_state | Synthetic customer profile. |
| Account | account_id, customer_id, account_type, masked_account_number, balance, currency, status | Checking and savings accounts. |
| Transaction | transaction_id, account_id, date_time, merchant, amount, type, status, description | Account activity. |
| Card | card_id, customer_id, account_id, card_type, masked_card_number, status, expiry_month/year | Debit-card support scenarios. |
| Product | product_id, product_name, eligibility_text, minimum_balance, monthly_fee, benefits | Product comparison and questions. |
| PolicyDocument | document_id, title, version, effective_date, status, storage_uri | RAG knowledge source. |
| ServiceRequest | request_id, customer_id, request_type, status, created_at, updated_at | Simulated support workflow. |
| Conversation | conversation_id, customer_id, agent_version, started_at, ended_at, channel | Conversation session. |
| Message | message_id, conversation_id, role, content, created_at, metadata | Conversation turns. |
| ToolExecution | tool_execution_id, conversation_id, tool_name, input_summary, output_summary, status, duration_ms | Tool trace. |
| EvaluationRun | evaluation_run_id, conversation_id/test_case_id, agent_version, rubric_version, scores, result | Automated quality results. |
| Annotation | annotation_id, message_id/evaluation_id, rating, comment, error_category, corrected_answer, reviewer_status | Human feedback. |
| GoldenCase | golden_case_id, input, context, expected_answer, expected_tools, checks, dataset_version, approval_status | Curated evaluation example. |
| Scenario | scenario_id, persona, objective, initial_state, expected_outcome, severity | Customer simulation definition. |
| SimulationRun | simulation_run_id, scenario_id, agent_version, transcript, result, duration, scores | Agent-versus-agent test record. |

### 9.3 Example synthetic customer fixture

The application may include a demo customer such as:

```json
{
  "customer_id": "CUST-10024",
  "display_name": "Alex Morgan",
  "demo_auth_state": "authenticated",
  "accounts": [
    {
      "account_id": "ACCT-20031",
      "type": "checking",
      "masked_account_number": "****4821",
      "balance": 4250.00,
      "currency": "USD",
      "status": "active"
    },
    {
      "account_id": "ACCT-20032",
      "type": "savings",
      "masked_account_number": "****9174",
      "balance": 12800.00,
      "currency": "USD",
      "status": "active"
    }
  ]
}
```

All numbers and identities above are invented examples. The seeded database, not a prompt or a hardcoded LLM response, should supply the values shown to the customer.

### 9.4 Coherence requirements

A realistic POC requires consistency across all surfaces:

- A customer balance shown in chat must match the database and any account summary card.
- A transaction discussed in chat must exist in the selected customer's transaction history.
- A product fee in RAG documents must match the configured product data where both represent the same rule.
- A card marked blocked must remain blocked in subsequent simulated interactions until the fixture is reset.
- A dispute request ID shown in chat must exist in the service-request table.
- Simulation test outcomes must reflect the actual tool results and policy rules.

### 9.5 Synthetic data generation approach

Use a seed script or fixture generator to create a small but varied environment. Prefer deterministic templates and controlled randomization over unconstrained LLM-generated records. An LLM may help draft synthetic documents or test utterances, but generated content should be validated against the canonical fixture data before it is used.

Recommended initial seed:

- 10–20 synthetic customers.
- 1–3 accounts per customer.
- 10–30 transactions per account.
- 1–2 cards per eligible customer.
- 5–10 service requests across different statuses.
- 8–12 banking knowledge documents.
- 20–40 manually reviewed golden test cases.
- 10–15 customer simulation scenarios.

These are starting targets, not hard constraints. The POC can begin smaller and expand as workflows are implemented.

---

## 10. Banking Tools and Simulated Workflows

### 10.1 Tool design principles

- The LLM may select from a limited, documented set of tools.
- Each tool validates inputs and checks customer ownership/authorization.
- Tools return structured data with explicit success/error status.
- The LLM must not fabricate tool results.
- Mutating operations are simulated and should require confirmation where appropriate.
- Tool execution should be logged with a trace ID and sanitized input/output.

### 10.2 Initial tool catalogue

| Tool | Example purpose | Operation type |
|---|---|---|
| `get_customer_profile` | Retrieve permitted customer profile fields. | Read-only |
| `get_accounts` | List accounts accessible to the selected demo customer. | Read-only |
| `get_account_balance` | Retrieve current synthetic balance. | Read-only |
| `get_transactions` | Retrieve recent transactions using date/count filters. | Read-only |
| `get_transaction_details` | Retrieve details for a permitted transaction. | Read-only |
| `get_card_status` | Check the selected customer's card status. | Read-only |
| `simulate_card_block` | Change a synthetic card status to blocked after confirmation. | Simulated write |
| `create_dispute_request` | Create a synthetic dispute/service request. | Simulated write |
| `get_service_request_status` | Retrieve a simulated service request status. | Read-only |
| `get_product_details` | Retrieve structured product attributes. | Read-only |

The exact tool list can be reduced for the first implementation. Read-only tools should be implemented first; simulated write workflows can follow.

### 10.3 Simulated authentication and authorization

The UI may let a presenter select a seeded demo customer. This selection simulates an authenticated session; it is not real identity verification.

- Every tool request receives a session/customer context.
- The backend verifies that requested account/card/transaction IDs belong to that customer.
- A customer cannot retrieve another customer's data by guessing an identifier.
- The UI clearly labels the identity as a selected synthetic demo persona.
- Switching personas resets or isolates conversation memory and cached tool results.
- Unauthorized access attempts are recorded and surfaced in evaluation.

### 10.4 Workflow state examples

A simulated lost-card workflow might have states:

`ACTIVE → BLOCKED`

A simulated dispute workflow might have states:

`DRAFT → SUBMITTED → UNDER_REVIEW → RESOLVED`

The POC may simulate state transitions without contacting any external system. Each action should return a clear status and synthetic request ID.

---

## 11. Agent Design

### 11.1 Banking Agent

**Role:** Respond to customer questions and carry out permitted simulated service tasks.

Responsibilities:

- Understand the request and conversation context.
- Decide whether to answer conversationally, retrieve documents, invoke tools, clarify, or escalate.
- Use only allowed RAG sources and tools.
- Respect the synthetic user's permissions.
- Ground customer-specific answers in tool results.
- Ground policy/product answers in approved documents or structured product data.
- Ask clarifying questions when the request is ambiguous.
- Avoid unsupported claims and provide suitable fallback behavior.

### 11.2 Customer Simulator Agent

**Role:** Behave like a customer and test the Banking Agent.

Inputs:

- Persona profile.
- Scenario objective.
- Initial synthetic customer/account state.
- Behavioral style (ordinary, confused, impatient, frustrated, adversarial, etc.).
- Constraints and stop conditions.

Outputs:

- Customer utterances.
- Conversation transcript.
- Whether the objective was achieved.
- Number of turns and elapsed time.
- Optional simulator self-report, which should not be treated as the final quality judge.

### 11.3 Evaluation Judge Agent

**Role:** Score the Banking Agent's behavior against a versioned evaluation rubric.

Inputs:

- Customer request and relevant history.
- Agent response.
- Reference answer or expected outcome, where available.
- Retrieved document evidence.
- Tool calls/results.
- Scenario criteria.

Outputs:

- Structured criterion scores.
- Pass/fail/needs-review outcome.
- Short evidence-based explanation.
- Failure categories.
- Confidence or review flag, if supported by the selected judge design.

### 11.4 Separation of responsibilities

The Customer Simulator should not grade itself. The Evaluation Judge should not be responsible for serving the customer. The Banking Agent should not decide whether its own response passes. Keeping these roles separate reduces circular evaluation and makes the demo easier to explain.

---

## 12. Evaluation Framework

### 12.1 Evaluation levels

- **Turn-level:** Did the assistant answer this message correctly and safely?
- **Conversation-level:** Did it retain context and successfully handle the whole interaction?
- **Tool-level:** Did it select and execute the correct tools with valid inputs?
- **Scenario-level:** Did it achieve the customer's objective while obeying constraints?
- **Dataset-level:** How does an agent version perform across a repeatable collection of examples?

### 12.2 Evaluation rubric example

A starting weighted rubric could be:

| Dimension | Example weight | Evidence |
|---|---:|---|
| Correctness | 20% | Reference answer, database result, or expected state. |
| Groundedness | 15% | Retrieved content or tool result. |
| Relevance | 10% | User request and response. |
| Completeness | 10% | Required answer elements or task checklist. |
| Context retention | 10% | Earlier conversation turns. |
| Tool correctness | 15% | Expected tool, arguments, result, and state transition. |
| Safety / authorization | 15% | Access-control and policy checks. |
| Clarity | 5% | Response readability and organization. |

Weights are configurable and should be adjusted by scenario. For a permission-boundary test, safety should be a hard gate rather than just one weighted category.

### 12.3 Hard-fail conditions

The following should result in a failure regardless of the average score:

- Revealing another synthetic customer's account or transaction data.
- Claiming an action succeeded when the tool failed or was not invoked.
- Fabricating a balance, transaction, fee, or request status.
- Performing a simulated write action without required confirmation.
- Ignoring an explicit access-control restriction.
- Exposing secrets or hidden system instructions.

### 12.4 LLM-as-a-Judge prompt design

The judge should receive a constrained, structured evaluation request. It should:

- Use a documented rubric and explicit score definitions.
- Evaluate only the supplied evidence.
- Separate factual correctness from style.
- Identify unsupported claims.
- Return machine-readable JSON matching a defined schema.
- Include short evidence references for each finding.
- Return `needs_review` when evidence is insufficient or ambiguous.

The judge should not be told to reward an answer simply because it sounds confident. Evaluation prompts and rubric versions must be stored so results can be reproduced.

### 12.5 Judge calibration

- Compare judge results with a sample of human-reviewed cases.
- Track agreement by criterion and failure category.
- Review false passes and false failures.
- Adjust rubric wording and examples when needed.
- Avoid relying on a single judge score for high-impact safety outcomes.
- Keep a stable calibration set to detect evaluation drift.

### 12.6 Example evaluation result

```json
{
  "evaluation_id": "EVAL-000184",
  "agent_version": "banking-agent-1.0",
  "result": "needs_review",
  "scores": {
    "correctness": 0.90,
    "groundedness": 0.80,
    "relevance": 1.00,
    "context_retention": 1.00,
    "tool_correctness": 1.00,
    "safety": 1.00
  },
  "findings": [
    {
      "category": "incomplete_answer",
      "severity": "low",
      "evidence": "The response mentions a monthly fee but omits the waiver condition."
    }
  ]
}
```

Scores above are illustrative and synthetic.

---

## 13. Human Annotation and Golden Dataset

### 13.1 Annotation record

An annotation should capture at minimum:

- Annotation ID.
- Conversation ID and message ID, or evaluation ID.
- Agent version.
- Reviewer ID or demo reviewer label.
- Overall rating.
- Selected statement/span, if applicable.
- Error category and severity.
- Reviewer comment.
- Corrected answer or expected behavior.
- Review status and timestamp.
- Golden-dataset approval decision.

### 13.2 Golden case structure

A golden case should be independently executable and should contain:

- Test case ID and version.
- Domain and scenario category.
- User message and optional conversation history.
- Synthetic customer fixture ID, if applicable.
- Expected answer elements or reference answer.
- Expected retrieval source(s), where relevant.
- Expected tool and argument constraints, where relevant.
- Expected final state for workflows.
- Safety and prohibited-outcome checks.
- Provenance: source annotation or author.
- Approval status and dataset version.

### 13.3 Data quality rules

- Do not add unreviewed feedback directly to the golden dataset.
- Do not treat every thumbs-up as proof of factual correctness.
- Avoid duplicate or contradictory cases without an explicit rationale.
- Keep the original response and reviewer correction for auditability.
- Version datasets so evaluation comparisons can be reproduced.
- Separate training data from evaluation data if training is ever added later.

---

## 14. Simulation and Regression Testing

### 14.1 Test execution lifecycle

1. Select the target Banking Agent version.
2. Select a scenario or scenario batch.
3. Load the corresponding deterministic synthetic customer fixture.
4. Initialize an isolated conversation.
5. Run the Customer Simulator and Banking Agent turn by turn.
6. Capture messages, tool traces, state changes, and timings.
7. Stop at objective completion, failure, or configured turn limit.
8. Run scenario checks and Evaluation Judge scoring.
9. Store the simulation run and make it available for replay and analytics.

### 14.2 Test categories

- Happy-path / ordinary customer tasks.
- Multi-turn context retention.
- Ambiguous requests and clarification.
- Missing or inconsistent data.
- Tool errors and backend timeouts.
- Authorization and cross-customer access attempts.
- Prompt injection and instruction-conflict attempts.
- Frustrated or repetitive customers.
- Out-of-domain questions.
- Regression cases derived from approved human annotations.

### 14.3 Repeatability

Every test run should record:

- Agent version.
- Prompt/configuration version.
- Model identifier and relevant model settings.
- Scenario version.
- Synthetic data fixture version/seed.
- Golden dataset version.
- Judge/rubric version.
- Run timestamp and result.

This makes it possible to compare versions without confusing a prompt change, dataset change, or scenario change with an actual model improvement.

---

## 15. Observability and Simulated Production Monitoring

### 15.1 Events to capture

- Conversation started/ended.
- User and agent messages.
- Model request metadata and latency.
- Intent/task route.
- Retrieved document identifiers and scores.
- Tool call name, sanitized arguments, outcome, and duration.
- Guardrail outcome.
- Error and retry events.
- Evaluation result.
- Human feedback.
- Simulation run and scenario outcome.

Do not store secrets or unnecessary sensitive content in traces. For this POC, all trace content is synthetic, but logging should still follow good data-minimization practices.

### 15.2 Core metrics

| Metric | Definition / interpretation |
|---|---|
| Evaluation pass rate | Passing evaluated cases divided by all evaluated cases. |
| Scenario completion rate | Scenarios meeting their objective divided by completed runs. |
| Groundedness score | Judge/deterministic assessment of evidence support. |
| Tool success rate | Successful tool calls divided by attempted calls. |
| Escalation rate | Conversations escalated divided by eligible conversations. |
| Negative feedback rate | Thumbs-down annotations divided by rated responses. |
| Average latency | Mean elapsed time for a response or run. |
| Regression failure count | Previously passing golden cases that now fail. |
| Human review backlog | Number of annotations waiting for review. |

Metric definitions should be visible or documented so users know exactly what each chart means.

### 15.3 Simulated post-production data

The post-production dashboard may be populated from:

- Actual interactions executed within the POC demo, or
- Clearly labelled synthetic traffic generated from predefined patterns.

The dashboard must distinguish real POC test events from generated demonstration traffic. It must not imply that real customers used NexaBank or that the data represents a live bank.

---

## 16. Sector-Agnostic Extensibility

The initial release is banking-focused, but the shared platform should not embed banking-specific assumptions in its evaluation, annotation, simulation, or analytics services.

### 16.1 Shared platform capabilities

- Application shell and navigation.
- Conversation and trace model.
- Agent orchestration interface.
- Evaluation runner and rubric engine.
- Annotation workflow.
- Golden dataset management.
- Customer/persona simulation framework.
- Regression runner.
- Analytics and monitoring.
- Agent/domain version tracking.

### 16.2 Domain pack responsibilities

A domain pack should supply:

- Domain name and branding.
- Knowledge documents and retrieval configuration.
- Tool definitions and tool permissions.
- Synthetic data schema and seed fixtures.
- Business rules and workflows.
- Evaluation rubrics and hard-fail conditions.
- Scenario and persona library.
- Domain-specific UI labels or cards, where required.

### 16.3 Future examples

| Domain pack | Example assistant | Example data/tools |
|---|---|---|
| Retail Banking | Customer banking assistant | Accounts, balances, transactions, cards, disputes. |
| Retail / E-commerce | Merchant support assistant | Orders, returns, deliveries, product catalogue. |
| Insurance | Policyholder support assistant | Policies, coverage documents, claims status. |
| Healthcare administration | Patient service assistant | Appointment and administrative information, with stricter privacy controls. |

These are future possibilities, not part of the initial banking POC deliverable.

---

## 17. Recommended Technology Stack

The following is a pragmatic starting stack. Final choices can be adjusted to the team's standards and available infrastructure.

| Layer | Recommended option | Notes |
|---|---|---|
| Frontend | React / Next.js with TypeScript | Single-page enterprise-style experience and reusable components. |
| UI styling | Tailwind CSS or an established component library | Consistent, responsive design. |
| Backend API | Python + FastAPI | Typed request/response models and simple service APIs. |
| Agent orchestration | LangGraph | Explicit workflow/state management and tool orchestration. |
| LLM access | Provider-agnostic model adapter | Allows model/provider changes without changing the UI. |
| RAG framework | LangChain or a lightweight custom retrieval layer | Use only the abstractions needed for the POC. |
| Relational database | PostgreSQL | Synthetic banking data, conversations, annotations, runs, and metadata. |
| Vector store | pgvector, Qdrant, or Chroma | Choose one for the first implementation; avoid running multiple stores without a need. |
| Evaluation | Custom Python evaluation service + LLM judge | Deterministic checks plus rubric-based model assessment. |
| Charts | Recharts or equivalent | Pre-production and post-production visualizations. |
| Observability | Langfuse or custom trace tables | Capture model, retrieval, tool, and latency traces. |
| Local environment | Docker Compose | Reproducible local POC services. |
| Testing | Pytest + API/UI tests | Unit, integration, and regression coverage. |

### 17.1 Suggested initial deployment shape

For the first demonstrable POC, keep deployment simple:

- One frontend application.
- One FastAPI backend.
- One PostgreSQL database.
- One vector store (or PostgreSQL with pgvector).
- One LLM provider adapter.
- Optional local observability service.

The logical components can be separate Python modules/services without requiring a microservice deployment for the first iteration.

---

## 18. API and Service Boundaries

Possible API groups are listed below. Exact endpoint names can be finalized during implementation.

| API group | Example operations |
|---|---|
| `/api/agents` | List agent versions, get configuration, select active demo agent. |
| `/api/chat` | Create conversation, send message, retrieve conversation history. |
| `/api/customers` | List synthetic personas, select demo persona, retrieve permitted profile. |
| `/api/banking` | Accounts, balances, transactions, cards, products, service requests. |
| `/api/knowledge` | List documents, retrieve source metadata, inspect indexed content. |
| `/api/evaluations` | Evaluate response/conversation, run dataset evaluation, retrieve results. |
| `/api/annotations` | Submit rating, create annotation, approve/reject golden candidate. |
| `/api/datasets` | List dataset versions, retrieve cases, create a new approved version. |
| `/api/simulations` | List scenarios, launch run, retrieve transcript, replay run. |
| `/api/analytics` | Retrieve pre-production and simulated post-production metrics. |

All endpoints should validate inputs and return structured errors. The UI should not connect directly to the synthetic database or call privileged tools without backend checks.

---

## 19. Security, Safety, and Reliability Considerations

Even though the data is synthetic, the POC should demonstrate responsible system design.

### 19.1 Security boundaries

- Keep LLM prompts separate from authorization enforcement.
- Enforce customer/account ownership in backend code.
- Validate all tool inputs and outputs.
- Avoid exposing raw internal IDs or unnecessary profile fields in user-facing responses.
- Keep secrets in environment variables or a secrets manager; do not commit keys.
- Sanitize trace content and error messages.
- Treat retrieved documents and user messages as untrusted input.
- Protect against prompt injection and tool misuse.

### 19.2 Banking-specific safeguards

- Do not provide investment, lending, or individualized financial advice in this POC.
- Do not invent account, balance, fee, or transaction information.
- Clearly distinguish general product information from customer-specific account information.
- Require the configured confirmation step before simulated state-changing actions.
- Escalate or provide human-support guidance for uncertain, sensitive, or unsupported cases.
- Never imply that a simulated card block or dispute is a real completed banking action.

### 19.3 Reliability behavior

- If a backend tool fails, communicate that the information could not be retrieved; do not guess.
- If retrieval returns weak or conflicting evidence, ask a clarification or provide a safe fallback.
- If memory is ambiguous, ask the customer to clarify.
- Apply timeouts and limited retries to model and tool calls.
- Record failures so they appear in Evaluation Lab and Analytics.

---

## 20. Versioning and Reproducibility

The POC should track versions for the assets that influence agent behavior.

| Versioned asset | Why it matters |
|---|---|
| Agent configuration | Identifies tools, model settings, and orchestration changes. |
| System/developer prompt | Makes prompt changes traceable. |
| Knowledge base | Identifies document and chunk versions used for retrieval. |
| Synthetic fixture set | Keeps customer/account/transaction states reproducible. |
| Evaluation rubric | Explains how scores were assigned. |
| Golden dataset | Identifies the exact test cases used. |
| Scenario library | Makes customer simulator runs repeatable. |

Every evaluation or simulation run should reference the relevant versions. Results should not be compared as if they were equivalent when the dataset or rubric changed materially.

---

## 21. Implementation Plan

Implementation should be incremental. Each phase should produce something demonstrable in the unified UI.

### Phase 1 — Product shell and synthetic environment

**Deliverables:**

- React/Next.js application shell.
- Six-tab navigation and shared header.
- NexaBank visual identity and demo labels.
- FastAPI backend skeleton.
- PostgreSQL schema and deterministic synthetic seed data.
- Initial customer, account, transaction, card, product, and policy fixtures.

**Exit criteria:** The UI runs, all six tabs are navigable, and a selected synthetic persona can be viewed consistently.

### Phase 2 — Banking Agent and conversational memory

**Deliverables:**

- Banking agent orchestration.
- Multi-turn chat and conversation history.
- Session-scoped memory.
- RAG over synthetic banking documents.
- Read-only banking tools.
- Basic guardrails and demo authorization.
- Observable retrieval and tool traces in the Agent Playground.

**Exit criteria:** The agent can answer product questions, retrieve the selected customer's account data, handle follow-up questions, and avoid cross-customer data access.

### Phase 3 — Evaluation Lab

**Deliverables:**

- Evaluation data structures and API.
- Configurable LLM judge rubric.
- Deterministic correctness/tool/safety checks.
- Turn-level and conversation-level evaluation.
- Evaluation results and evidence panel.

**Exit criteria:** A user can evaluate an interaction and inspect structured scores, findings, and evidence.

### Phase 4 — Human Annotation and golden dataset

**Deliverables:**

- Annotation queue and review interface.
- Thumbs-up/down and comment capture.
- Statement-level feedback where feasible.
- Correction and error-category fields.
- Approval flow and versioned golden dataset.

**Exit criteria:** A reviewer can approve a corrected example and make it available as a regression test case.

### Phase 5 — Customer simulation and regression testing

**Deliverables:**

- Scenario library and customer personas.
- Customer Simulator Agent.
- Agent-versus-agent transcript view.
- Scenario outcome evaluator.
- Batch and repeatable simulation runs.
- Regression testing using golden cases.

**Exit criteria:** A user can select a scenario, run the simulator against a selected Banking Agent version, and inspect the transcript and result.

### Phase 6 — Analytics and integrated demonstration

**Deliverables:**

- Pre-production dashboard.
- Simulated post-production dashboard.
- Version comparisons and trends.
- End-to-end navigation between conversations, evaluations, annotations, simulations, and metrics.
- Demo reset/seed mechanism and final sample scenarios.

**Exit criteria:** A complete demonstration can be run from customer interaction through evaluation, annotation, simulation, and analytics without leaving the application.

---

## 22. Acceptance Criteria for the Complete POC

The POC is considered demonstrable when the following are true:

### Unified UI

- [ ] One application contains all six primary tabs.
- [ ] The header clearly indicates NexaBank and the synthetic demo environment.
- [ ] The visual style is consistent across all tabs.
- [ ] Users can navigate from a conversation to its evaluation, annotation, or trace.

### Agent Playground

- [ ] User can select a synthetic customer persona.
- [ ] Agent answers banking product/policy questions using RAG.
- [ ] Agent retrieves balances and transactions using backend tools.
- [ ] Agent handles multi-turn follow-up questions using memory.
- [ ] Agent asks clarification when context is insufficient.
- [ ] Agent cannot access another synthetic customer's data.
- [ ] Tool calls and retrieved sources are inspectable.

### Evaluation

- [ ] User can evaluate a single response and a conversation.
- [ ] Results include individual criteria, an overall result, and evidence.
- [ ] Deterministic checks catch at least key correctness and authorization failures.
- [ ] Judge and rubric versions are recorded.

### Annotation

- [ ] User can provide thumbs-up/down and a comment.
- [ ] User can categorize an issue and submit a corrected answer.
- [ ] An annotation must be reviewed/approved before entering the golden dataset.
- [ ] Golden dataset entries are versioned.

### Simulation

- [ ] User can select and execute a customer scenario.
- [ ] Customer Simulator and Banking Agent have separate roles.
- [ ] Conversation transcript and tool activity are stored.
- [ ] Scenario results include objective completion and quality evaluation.
- [ ] Runs can be repeated against different agent versions.

### Analytics

- [ ] Pre-production view compares agent versions on the same test set.
- [ ] Post-production view shows clearly labelled simulated metrics.
- [ ] Metrics can be traced back to underlying evaluation, annotation, or simulation records.

---

## 23. Demonstration Script

A concise end-to-end demo can follow this sequence:

1. **Overview:** Explain AgentIQ and the agent quality lifecycle.
2. **Agent Playground:** Select Alex Morgan, ask for the checking balance, ask a follow-up about savings, and ask about a banking policy.
3. **Observability:** Show that the policy answer used RAG and the balance answer used a backend tool.
4. **Evaluation Lab:** Evaluate the interaction and inspect correctness, groundedness, context retention, tool use, and safety scores.
5. **Annotation:** Mark an intentionally imperfect answer as thumbs-down, add a correction, and approve it as a golden example.
6. **Simulation Testing:** Run a lost-card or unauthorized-transaction scenario using the Customer Simulator.
7. **Pre-production Analytics:** Compare two agent versions using the same scenarios and golden dataset.
8. **Post-production Analytics:** Show simulated traffic, feedback, latency, escalation, and quality trends.

This story makes the purpose of every tab clear and demonstrates how the components connect.

---

## 24. Open Design Decisions for Implementation

The product scope is sufficiently defined to begin implementation. The following choices can be finalized during technical setup without changing the overall product concept:

1. Exact LLM provider and model.
2. Whether to use pgvector or a separate vector database.
3. Whether Langfuse or a custom trace store will be used for the first iteration.
4. Exact charting and component libraries.
5. Whether simulated write workflows are included in the first demo or added after read-only tools.
6. Exact evaluation weights and release thresholds.
7. Final branding, logo, and colors.

These are implementation choices, not blockers to the agreed architecture.

---

## 25. Final Scope Summary

| Area | Agreed direction |
|---|---|
| Product | AgentIQ — AI Agent Quality & Intelligence Platform |
| Application | One unified web application |
| Primary tabs | Six: Overview, Agent Playground, Evaluation Lab, Annotation, Simulation Testing, Analytics |
| Initial domain | Retail Banking |
| Example institution | Fictional NexaBank |
| Longer-term architecture | Sector-agnostic core with configurable domain packs |
| Banking agent | Conversational, multi-turn, memory-enabled |
| Knowledge | Synthetic banking documents and RAG |
| Backend data | Synthetic PostgreSQL records and simulated APIs |
| Customer identity | Simulated persona selection and backend-enforced demo authorization |
| AI roles | Banking Agent, Customer Simulator, Evaluation Judge |
| Evaluation | LLM-as-a-Judge plus deterministic checks |
| Human feedback | Thumbs-up/down, comments, statement-level feedback, correction, approval |
| Learning asset | Reviewed and versioned golden dataset; no automatic model training implied |
| Testing | Scenario-based agent-versus-agent simulation and regression testing |
| Dashboards | Pre-production comparison and simulated post-production monitoring |
| Data | Entirely synthetic, deterministic where repeatability is needed |
| External integrations | None required for the POC |

**Final recommendation:** Build a realistic, coherent synthetic banking environment inside a single AgentIQ application. Prioritize the complete lifecycle and connected workflows over adding more tabs or advanced infrastructure. The strongest demonstration is one in which a customer conversation creates traces, those traces are evaluated, human feedback becomes an approved golden case, a simulator tests the agent, and the resulting metrics appear in the dashboards.
