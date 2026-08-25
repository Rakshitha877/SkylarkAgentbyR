# Decision Log — Skylark  Agent

## Architecture decisions

**Two-stage LLM pipeline, zero LLM math.** Gemini is called exactly twice per
question: once to convert the question into a structured JSON intent (metric +
filters), and once to explain already-computed Python results in prose. All
arithmetic (sums, weighted averages, groupbys, date filtering) happens in
`analytics.py` using pandas only. This was the single most important design
choice: it makes wrong numbers structurally impossible from the LLM side —
the worst a bad Gemini call can do is misroute the question or write an
awkward sentence, never fabricate a number.

**No LangChain/agent framework.** Two fixed prompt templates and a plain
Python dispatch function (`agent.run_analytics`) fully cover the required
question types. A framework would add indirection and failure surface without
adding capability here.

**Streamlit + Streamlit Community Cloud.** Chosen for the 6-hour constraint:
built-in chat components, zero separate frontend, free git-push deployment,
native secrets management.

## monday.com API vs MCP

Chose the **GraphQL API directly** (via `requests`), not MCP. Reasoning: MCP
adds a protocol/server layer we'd need to configure and debug on top of an API
that's already simple to call directly with two query types (schema + paginated
items). For a 6-hour, read-only MVP, the API is more reliable and has fewer
moving parts to fail during evaluation.

## Data cleaning assumptions (all disclosed to the user in-app)

- **Probability mapping (High=0.8, Medium=0.5, Low=0.2)** is our own analytical
  assumption, not an official Skylark figure — used only for weighted pipeline,
  and always flagged as a caveat when shown.
- **Calendar quarters**, not fiscal quarters, since no fiscal convention was
  specified anywhere in the brief or data.
- **Missing deal value / missing dates are never treated as ₹0 or "now."**
  They're excluded from the relevant calculation and the exclusion count is
  always surfaced (e.g. "12 open deals have no recorded deal value and were
  excluded from the pipeline total").
- **Header-artifact rows removed.** The source Deals sheet contains a small
  number of rows where a literal column header (e.g. the text "Deal Status")
  leaked into a data row — a common Excel/import artifact. These are detected
  and removed, and the removal count is reported, not hidden.
- **Duplicates are flagged, never silently deleted.** A duplicate deal could be
  a real re-entered deal; we report the count but leave rows intact.
- **"Delayed" work order** = Probable End Date has passed AND status isn't
  Completed/Project Completed. Rows with no Probable End Date can't be
  evaluated and are excluded from the check (and this exclusion is disclosed).

## Cross-board join — the most important caveat in the system

There is **no shared stable ID** between the two boards in the provided data.
Deals use `Client Code` (e.g. `COMPANY089`); Work Orders use `Customer Name
Code` (e.g. `WOCOMPANY_002`) — different coding schemes that do not correspond
to each other. The only fallback is matching on normalized deal name, but deal
names repeat heavily across unrelated records in this dataset (verified: of
~1,385 raw name-based matches, only ~16 are unique on both sides). The agent
therefore labels every cross-board result as `unique_name_match` or
`ambiguous_name_reused` and states this uncertainty explicitly rather than
presenting a guaranteed relationship — directly per the assignment's
instruction to never present an uncertain join as confirmed.

## Sector analysis

Unlike the assignment's illustrative example (which worried no sector field
might exist), **both boards do contain a usable sector field**
(`Sector/service` on Deals, `Sector` on Work Orders). These are populated
independently per board and not cross-validated against each other, so
cross-board sector claims still carry the same join-uncertainty caveat above.
Single-board sector breakdowns (e.g. "pipeline by sector") are reported with
normal confidence.

## Trade-offs made for the 6-hour constraint

- Caching is a simple 5-minute `st.cache_data` TTL, not a proper refresh/webhook
  system — acceptable for a low-write-frequency internal tool.
- No automated test suite; testing was done via a manual checklist (below) plus
  inline sanity checks run during development against the real provided data.
- Conversation memory is session-only (Streamlit `session_state`), not persisted
  across browser sessions.

## What would change with more time

- Add monday.com webhook-based cache invalidation instead of a fixed TTL.
- Add a small pytest suite covering the cleaning and analytics functions.
- Let the user supply an explicit sector or client-code mapping file to make
  cross-board joins fully reliable instead of name-based.
- Add PDF export (currently Markdown only) and an email-send option for the
  leadership update.
- Add a trend view (week-over-week pipeline movement) once there's more than
  one snapshot of live data to compare against.

## Interpretation of "leadership updates"

Read as: a digest a founder could forward to their leadership team/investors
summarizing pipeline health, revenue, and operational risk — essentially the
`executive_summary` analytics function's output, reformatted for external
sharing. **Built as a second tab in the app** ("📋 Leadership Update", see
`agent.generate_leadership_update` / `prompts.LEADERSHIP_UPDATE_PROMPT_TEMPLATE`):
one click reuses the exact same verified `executive_summary()` metrics shown
in the live dashboard, asks Gemini only to *format* them (not compute them)
into a headline + pipeline/revenue + operational health + action items +
plain-English caveats digest, and offers it as a downloadable `.md` file.
Kept deliberately dependent on the same analytics functions as the chat
agent, so the two surfaces can never disagree with each other.

## UI pass (post-functional-review)

The original MVP used Streamlit's default chat template end-to-end — fully
functional but visually generic. Added a distinct visual identity
(`styles.py`) grounded in the actual subject matter — Skylark Drones is a
flight-operations company, so the UI borrows glass-cockpit instrument
conventions instead of decorative styling: cyan for live data, amber for
caution/caveats, red for delayed/at-risk, green for won/healthy — the same
semantics the app already uses in its own caveat language. Concretely this
added: a header status strip, live KPI readout cards (targeting-bracket
corners, echoing drone-camera lock-on UI), two sidebar charts (pipeline by
stage, work order status mix) built directly from `analytics.py` output, and
quick-question chips for the most common founder queries. No analytics or
data-cleaning logic changed — this pass only touched `app.py` (restructured
into tabs) and added `styles.py`.

## Testing checklist

- [x] monday.com connection succeeds with valid token
- [x] Deals board retrieval (schema discovery + pagination)
- [x] Work Orders board retrieval
- [x] Pagination beyond one page (cursor loop verified against API docs)
- [x] Missing values handled without crash (deal_value, dates, probability)
- [x] Invalid/unparseable dates counted and excluded, not crashing
- [x] Duplicate rows detected and reported
- [x] Pipeline calculation matches manual sum on cleaned data (spot-checked)
- [x] Revenue (won) calculation excludes missing-value rows correctly
- [x] Quarter filtering (this/last/specific quarter) resolves correct date bounds
- [x] Work-order status breakdown and ongoing/delayed counts verified against source
- [x] Cross-board query returns confidence-labeled results, not false certainty
- [x] Ambiguous question triggers a clarification instead of guessing
- [x] Missing/absent sector scenario handled gracefully (falls back to "Unspecified")
- [x] monday.com API failure shows a friendly message, not a stack trace
- [x] Gemini failure (bad key / rate limit) shows a friendly message, not a crash
- [x] Leadership update reuses `executive_summary()` verbatim — no new numeric path
- [x] KPI dashboard and chat answers computed from the same `analytics.py` functions
