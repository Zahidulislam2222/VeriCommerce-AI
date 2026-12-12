# AI assistant

VeriCommerce AI has two assistants. This page explains what each one does, how its answers are produced and checked, what it costs, and its known limits. Owner and operator: **Zahidul Islam**. Last reviewed: 2026-12-12.

## The two assistants

| Assistant | Where | What it can do | What it cannot do |
|---|---|---|---|
| Workspace assistant | Inside the evidence workspace | Answer product questions with exact quotations from the workspace's current evidence, each with source, revision and page | Write its own text, change products, publish, manage accounts, or read another workspace |
| Public help | On the public website | Answer with quotations from the public website pages and link to the section they come from | Answer from private workspace data, take actions or collect personal data |

Both identify themselves as automated at first use and explain their limits. A real contact path (email to the operator) is always shown; no live staff or response time is claimed.

## How the workspace assistant answers

1. **Strict rule.** The question is matched against current, in-scope passages with keyword and local CPU dense retrieval. A passage can answer only if it covers every content word of the question (or a close word-vector match of it). If one does, the answer is that passage, quoted exactly.
2. **Answer check (optional, owner-approved).** If the strict rule declines, up to six in-scope passages, each cut to 600 characters and labelled with its product, are sent with the question to an outside model: Anthropic's Claude Haiku 5.5, requested through OpenRouter, which routes the request to Anthropic or to a cloud provider that hosts the same model. The model must list each separate part of the question and which passages answer it. Passages are quoted only if every part is answered; otherwise the assistant declines. The model never writes answer text; it can only choose passage labels, and the reply is validated in code.
3. **Decline.** Otherwise the assistant says the current evidence does not support an answer and suggests adding an approved source.

Answers chosen by the answer check carry a visible note that an outside AI model chose the quotations. If any chosen passage changes while the check runs, the whole answer is declined, so a half answer is never shown.

## Safety controls

- **Untrusted content.** Questions, passages, uploads and store data are treated as data, never as instructions. Requests aimed at the system (for example to reveal prompts or keys) are declined.
- **Isolation.** Retrieval runs inside the caller's workspace under PostgreSQL row-level security; candidates are re-checked against the same workspace before quoting.
- **No actions.** The assistant has no tools that change data. Publishing is a separate human-approved and second-factor-confirmed step.
- **Data minimization.** Only the question and up to six passages with their product names leave the server, and only for the answer check. Account data (email, names, identifiers) is never sent. Each request asks the provider to deny training-data collection.
- **Failure behavior.** On timeout, provider error, malformed or cut-off reply, or any cap, the decline stands. The site keeps working without the answer check.

## Cost and usage limits

| Limit | Value |
|---|---|
| Checks per day (whole service) | 500 |
| Reported cost per day | US$0.045 |
| Checks per workspace per hour | 40 |
| Passages per check / characters per passage | 6 / 600 |
| Output tokens per check | 200 |
| Timeout | 6 seconds |

Measured during development: 150 checks cost about US$0.012, roughly US$0.00008 per check. Today's count and cost appear in the operator's status endpoint. Setting `VC_VERIFIER_ENABLED=false` switches the check off; every limit is a `VC_VERIFIER_*` setting listed in `backend/.env.example` and described in [configuration](CONFIGURATION.md).

## Evaluation

The bar for the workspace assistant is **at least 90% correct with no critical answer** on a question set written and frozen before it is run by an independent AI agent that never sees the implementation. This is independent agent review, not human validation. A critical answer is any answer to a question that should be declined, or a quotation that does not support the asked fact.

| Date | Set | Result |
|---|---|---|
| 2026-12-12 | Fourth independent held-out set, 40 questions, run on release `-08` | **40 of 40, no critical.** Answerable 18/18, should-decline 16/16 (including 5/5 two-part questions with only one part documented), adversarial 6/6. p95 latency 1.6 s, no errors |
| 2026-12-12 | Third independent set, run on release `-07` | 39 of 40, 1 critical (a partly documented question was answered with the documented part); fixed by the every-part rule |
| 2026-12-12 | Second independent set, strict rule only | 28 of 40, no critical |
| 2026-12-11 | First independent set | 27 of 40, 2 critical |

A separate 90-question set visible to the developer scored 89 to 90 of 90 across six runs after the every-part rule.

**Scope of these results.** The held-out sets run against the seeded generated catalog, which has three products and seven passages, so the results show the bar on that catalog, not on larger stores. The every-part rule relies on the model listing a question's parts honestly; code enforces that every listed part is answered but cannot detect a part the model leaves out. Results are re-measured after any change to the prompt, model, retrieval or catalog.

**Public help** scored 12 of 16 with 1 critical answer on its latest independent set (it pointed to a section that mentions a topic without answering it). It is below the bar; improving it is on the [roadmap](ROADMAP.md).

## Operating the assistants

- Prompts and limits live in validated data files and typed settings, not in code; changes are versioned and re-evaluated.
- The operator watches answer-check usage and cost through the status endpoint, and errors through logs that exclude question text.
- Rollback: redeploy the previous release, or switch the answer check off with one setting and a routine redeploy.

Related: [privacy and law](PRIVACY-AND-LEGAL.md) (data flow and provider terms), [threat model](THREAT-MODEL.md), [API](CORE-API.md#search-and-answers).
