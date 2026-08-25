# Skylark Drones — monday.com BI Agent

A conversational business-intelligence agent that answers founder-level questions
about Skylark Drones' sales pipeline and work orders by reading live data from
two monday.com boards.

**Architecture:** the LLM (Gemini) never calculates numbers. It only (1) interprets
the founder's question into a structured intent, and (2) explains verified numbers
computed entirely in Python/pandas. This eliminates numeric hallucination risk.

```
Question → Gemini (intent) → Python analytics (pandas) → Gemini (explain) → Answer
```

## Project structure

```
skylark-bi-agent/
├── app.py              # Streamlit chat UI, entry point
├── monday_client.py    # Read-only GraphQL client for monday.com (pagination, schema discovery)
├── data_cleaner.py      # Cleaning/normalization layer + data quality reporting
├── analytics.py         # All business-metric functions (no LLM math)
├── agent.py             # Orchestrates intent → analytics → explanation (+ leadership update)
├── prompts.py            # Gemini prompt templates
├── styles.py              # "Flight Deck" visual theme (CSS + KPI card / header builders)
├── config.py             # Secrets loading + column-name mappings + documented assumptions
├── requirements.txt
├── .env.example           # Template for local secrets
└── .streamlit/
    └── secrets.toml.example   # Template for Streamlit Cloud secrets
```

## 1. monday.com setup

1. Create a free monday.com account if you don't have one.
2. Import the two provided Excel files as two separate boards:
   - `Deal_funnel_Data.xlsx` → a board named e.g. **"Deal tracker"**
   - `Work_Order_Tracker_Data.xlsx` → a board named e.g. **"work order tracker"**
     - ⚠️ In this file, the real column headers are on the **second row** of the sheet.
       When importing, make sure your importer treats that row as the header
       (most monday.com/Excel importers let you pick the header row).
3. Get your **API token**: click your avatar → *Admin* (or *Developers*) →
   *My Access Tokens* → copy your personal token.
4. Get your **board IDs**: open each board in the browser; the ID is the number
   in the URL, e.g. `https://yourteam.monday.com/boards/1234567890`.

The app discovers each board's columns dynamically (by visible title, not by
column ID) — see `config.py` for the mapping layer. If your imported board uses
different visible column titles than the source Excel files, update the
`DEALS_COLUMN_MAP` / `WORK_ORDERS_COLUMN_MAP` dictionaries in `config.py` to match.

## 2. Gemini setup

1. Go to [Google AI Studio](https://aistudio.google.com/) and generate an API key.
2. The free tier is sufficient for this demo (2 Gemini calls per question).

## 3. Local setup

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# then edit .env and fill in your real values:
#   MONDAY_API_TOKEN=...
#   GEMINI_API_KEY=...
#   DEALS_BOARD_ID=...
#   WORK_ORDERS_BOARD_ID=...

streamlit run app.py
```

The app will open at `http://localhost:8501`.

## 4. Deployment (Streamlit Community Cloud)

1. Push this repository to GitHub (secrets are gitignored — they will NOT be pushed).
2. Go to [share.streamlit.io](https://share.streamlit.io/), connect your GitHub repo,
   and set the main file to `app.py`.
3. In the app's **Settings → Secrets**, paste:
   ```toml
   MONDAY_API_TOKEN = "..."
   GEMINI_API_KEY = "..."
   DEALS_BOARD_ID = "..."
   WORK_ORDERS_BOARD_ID = "..."
   ```
4. Deploy. The public URL is your hosted prototype.

## 5. What's in the UI

The app is a single Streamlit page with two tabs, styled as a drone
flight-ops console ("Flight Deck") rather than the default chat template —
see `styles.py` for the design tokens:

- **Header strip** — connection status ("LINK NOMINAL" / "CHECK CONFIG").
- **Live KPI readouts** — Active Pipeline, Weighted Pipeline, Won Revenue,
  Needs Attention, Delayed Projects — computed by the exact same
  `analytics.py` functions the chat agent calls, so the dashboard and the
  chat answers can never disagree.
- **💬 Ask the Agent** — the conversational interface (unchanged pipeline:
  Gemini intent → pandas math → Gemini explanation).
- **📋 Leadership Update** — implements the assignment's optional
  requirement ("the agent should help prepare data for leadership updates").
  One click compiles the same verified `executive_summary()` metrics into a
  forwardable Markdown digest (headline, pipeline & revenue, operational
  health, action items, and a plain-English caveats section), downloadable
  as `.md`. Gemini only formats the already-computed numbers — it does not
  calculate anything new.
- **Sidebar** — data-quality/cleaning report, two live charts (pipeline by
  stage, work order status mix), and quick-question chips for the most
  common founder queries.

## 6. Example questions to try

- "How is our pipeline looking?"
- "What's our pipeline for this quarter?"
- "Which stage has the most pipeline?"
- "Which deals need attention?"
- "How many work orders are ongoing?"
- "Which projects are delayed?"
- "Give me an executive summary."
- "Which customers have both active deals and ongoing work?" *(will disclose match uncertainty — see Decision Log)*

## 7. Known limitations

See `DECISION_LOG.md` for the full list of assumptions, trade-offs, and what
would be improved with more time.

## 8. Testing checklist

See the "Testing" section of `DECISION_LOG.md`.
