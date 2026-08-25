"""
styles.py
---------
Visual identity for the Skylark BI Agent, styled as a drone flight-ops
console rather than a generic chat template.

Design grounding: Skylark Drones works in aerial survey and flight
operations, so the UI borrows from glass-cockpit / flight-instrument
conventions instead of decorative color:
  - cyan  = primary live data (telemetry green-cyan, like an attitude display)
  - amber = caution / caveat (matches the app's own "disclose uncertainty"
            philosophy in data_cleaner.py and analytics.py)
  - red   = delayed / at-risk
  - green = won / completed / healthy

This file only builds a CSS string; app.py injects it once via
st.markdown(..., unsafe_allow_html=True). No other module depends on it.
"""

THEME_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=Inter:wght@400;500;600;700&display=swap');

:root {
    --bg: #0A0E14;
    --panel: #121822;
    --panel-2: #161D29;
    --border: #232D3B;
    --text: #E8EDF2;
    --text-muted: #8A96A3;
    --cyan: #5EEAD4;
    --cyan-dim: rgba(94, 234, 212, 0.14);
    --amber: #FBBF24;
    --amber-dim: rgba(251, 191, 36, 0.12);
    --red: #F87171;
    --red-dim: rgba(248, 113, 113, 0.12);
    --green: #4ADE80;
    --green-dim: rgba(74, 222, 128, 0.12);
}

/* ---------- base canvas ---------- */
.stApp {
    background:
        linear-gradient(180deg, rgba(94,234,212,0.035) 0%, rgba(10,14,20,0) 320px),
        repeating-linear-gradient(0deg, rgba(94,234,212,0.035) 0px, rgba(94,234,212,0.035) 1px, transparent 1px, transparent 42px),
        repeating-linear-gradient(90deg, rgba(94,234,212,0.035) 0px, rgba(94,234,212,0.035) 1px, transparent 1px, transparent 42px),
        var(--bg);
    color: var(--text);
    font-family: 'Inter', sans-serif;
}
section[data-testid="stSidebar"] {
    background: var(--panel);
    border-right: 1px solid var(--border);
}
[data-testid="stHeader"] { background: transparent; }
#MainMenu, footer { visibility: hidden; }

/* ---------- flight-deck header band ---------- */
.deck-header {
    border: 1px solid var(--border);
    border-left: 3px solid var(--cyan);
    background: linear-gradient(90deg, var(--cyan-dim), transparent 60%), var(--panel);
    border-radius: 6px;
    padding: 18px 22px;
    margin-bottom: 18px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
}
.deck-callsign {
    font-family: 'Space Mono', monospace;
    font-size: 12px;
    letter-spacing: 0.18em;
    color: var(--cyan);
    text-transform: uppercase;
    margin: 0 0 6px 0;
}
.deck-title {
    font-family: 'Inter', sans-serif;
    font-weight: 700;
    font-size: 26px;
    margin: 0;
    color: var(--text);
}
.deck-sub {
    font-family: 'Inter', sans-serif;
    color: var(--text-muted);
    font-size: 13.5px;
    margin-top: 4px;
}
.deck-status {
    font-family: 'Space Mono', monospace;
    font-size: 11.5px;
    letter-spacing: 0.06em;
    color: var(--green);
    background: var(--green-dim);
    border: 1px solid rgba(74,222,128,0.35);
    border-radius: 20px;
    padding: 5px 12px;
    white-space: nowrap;
}
.deck-status.deck-status--warn {
    color: var(--amber); background: var(--amber-dim); border-color: rgba(251,191,36,0.35);
}

/* ---------- KPI readout cards (targeting-bracket corners) ---------- */
.kpi-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 6px; }
.kpi-card {
    position: relative;
    background: var(--panel-2);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 14px 16px 12px 16px;
}
.kpi-card::before, .kpi-card::after,
.kpi-card .kpi-br::before, .kpi-card .kpi-br::after { content: ""; }
.kpi-card::before {
    position: absolute; top: -1px; left: -1px; width: 10px; height: 10px;
    border-top: 2px solid var(--cyan); border-left: 2px solid var(--cyan);
}
.kpi-card::after {
    position: absolute; bottom: -1px; right: -1px; width: 10px; height: 10px;
    border-bottom: 2px solid var(--cyan); border-right: 2px solid var(--cyan);
}
.kpi-card.kpi-amber::before, .kpi-card.kpi-amber::after { border-color: var(--amber); }
.kpi-card.kpi-red::before, .kpi-card.kpi-red::after { border-color: var(--red); }
.kpi-card.kpi-green::before, .kpi-card.kpi-green::after { border-color: var(--green); }
.kpi-label {
    font-family: 'Space Mono', monospace;
    font-size: 10.5px;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--text-muted);
    margin: 0 0 6px 0;
}
.kpi-value {
    font-family: 'Space Mono', monospace;
    font-size: 21px;
    font-weight: 700;
    color: var(--text);
    margin: 0;
}
.kpi-foot { font-size: 11px; color: var(--text-muted); margin-top: 4px; }

/* ---------- section labels ---------- */
.deck-section-label {
    font-family: 'Space Mono', monospace;
    font-size: 11px;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--cyan);
    border-bottom: 1px solid var(--border);
    padding-bottom: 6px;
    margin: 22px 0 12px 0;
}

/* ---------- caveat / data-quality strip ---------- */
.caveat-strip {
    border-left: 3px solid var(--amber);
    background: var(--amber-dim);
    color: var(--text);
    font-size: 12.5px;
    padding: 8px 12px;
    border-radius: 3px;
    margin-bottom: 6px;
}

/* ---------- chat bubbles ---------- */
[data-testid="stChatMessage"] {
    background: var(--panel-2);
    border: 1px solid var(--border);
    border-radius: 8px;
}

/* ---------- quick-question chips ---------- */
div[data-testid="stButton"] > button {
    background: var(--panel-2);
    border: 1px solid var(--border);
    color: var(--text);
    font-size: 12.5px;
    border-radius: 20px;
    padding: 4px 14px;
}
div[data-testid="stButton"] > button:hover {
    border-color: var(--cyan);
    color: var(--cyan);
}

/* ---------- tabs ---------- */
button[data-baseweb="tab"] {
    font-family: 'Space Mono', monospace;
    font-size: 12px;
    letter-spacing: 0.06em;
    text-transform: uppercase;
}
</style>
"""


def kpi_card_html(label: str, value: str, foot: str = "", tone: str = "") -> str:
    """tone: '', 'amber', 'red', or 'green' — maps to bracket color.

    NOTE: this returns a single unindented line deliberately. Streamlit's
    markdown renderer treats any line indented 4+ spaces as a fenced code
    block, so multi-line/indented HTML here would render as literal text
    instead of a styled card — keep this on one line if you edit it.
    """
    tone_class = f"kpi-{tone}" if tone else ""
    foot_html = f'<div class="kpi-foot">{foot}</div>' if foot else ""
    return (
        f'<div class="kpi-card {tone_class}">'
        f'<p class="kpi-label">{label}</p>'
        f'<p class="kpi-value">{value}</p>'
        f'{foot_html}'
        f'</div>'
    )


def header_html(status_ok: bool, board_summary: str) -> str:
    """Single unindented line — see note in kpi_card_html() above."""
    status_class = "" if status_ok else "deck-status--warn"
    status_text = "LINK NOMINAL" if status_ok else "CHECK CONFIG"
    return (
        f'<div class="deck-header">'
        f'<div>'
        f'<p class="deck-callsign">SKYLARK AGENT</p>'
        f'<p class="deck-title">🛰️ Business Intelligence Agent</p>'
        f'<p class="deck-sub">{board_summary}</p>'
        f'</div>'
        f'<div class="deck-status {status_class}">● {status_text}</div>'
        f'</div>'
    )
