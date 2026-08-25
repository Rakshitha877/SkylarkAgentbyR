"""
app.py
------
Streamlit conversational interface, styled as a drone flight-ops console
("Flight Deck") instead of the default chat template.

Structure:
  - Loads + cleans data once per session (cached, short TTL)
  - Flight Deck header + live KPI readouts (from analytics.executive_summary)
  - Two tabs: Ask (chat) and Leadership Update (export digest)
  - Sidebar: data-quality summary + quick-question chips + charts
  - All errors surfaced as friendly messages, never raw stack traces
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from config import DEALS_BOARD_ID, WORK_ORDERS_BOARD_ID, MONDAY_API_TOKEN, GEMINI_API_KEY
from monday_client import fetch_all_items, MondayAPIError
from data_cleaner import clean_deals, clean_work_orders
from agent import answer_question, generate_leadership_update, AgentError
import analytics
from styles import THEME_CSS, kpi_card_html, header_html

st.set_page_config(page_title="Skylark BI Agent", page_icon="🛰️", layout="wide")
st.markdown(THEME_CSS, unsafe_allow_html=True)

CHART_COLORS = ["#5EEAD4", "#FBBF24", "#4ADE80", "#F87171", "#818CF8", "#F472B6", "#94A3B8"]


@st.cache_data(ttl=300, show_spinner=False)
def load_data():
    """Fetch + clean both boards. Cached 5 minutes so repeated questions in the
    same session don't re-hit the monday.com API every time."""
    deals_raw = fetch_all_items(DEALS_BOARD_ID)
    wo_raw = fetch_all_items(WORK_ORDERS_BOARD_ID)
    deals_df, deals_report = clean_deals(deals_raw)
    wo_df, wo_report = clean_work_orders(wo_raw)
    return deals_df, wo_df, deals_report, wo_report


def check_config():
    missing = []
    if not MONDAY_API_TOKEN:
        missing.append("MONDAY_API_TOKEN")
    if not GEMINI_API_KEY:
        missing.append("GEMINI_API_KEY")
    if not DEALS_BOARD_ID:
        missing.append("DEALS_BOARD_ID")
    if not WORK_ORDERS_BOARD_ID:
        missing.append("WORK_ORDERS_BOARD_ID")
    return missing


def fmt_currency(value: float) -> str:
    if value is None:
        return "—"
    if abs(value) >= 1e7:
        return f"₹{value / 1e7:.2f}Cr"
    if abs(value) >= 1e5:
        return f"₹{value / 1e5:.2f}L"
    return f"₹{value:,.0f}"


def empty_plot_layout(fig, title):
    fig.update_layout(
        title=dict(text=title, font=dict(family="Space Mono, monospace", size=13, color="#8A96A3")),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color="#E8EDF2", size=12),
        margin=dict(t=40, b=10, l=10, r=10),
        height=260,
        showlegend=False,
    )
    return fig


# ---------------------------------------------------------------------------
# Config / data loading gate
# ---------------------------------------------------------------------------
missing_config = check_config()

st.markdown(
    header_html(
        status_ok=not missing_config,
        board_summary="Live read-only feed from two monday.com boards — Deals & Work Orders.",
    ),
    unsafe_allow_html=True,
)

if missing_config:
    st.error(
        "Missing configuration: " + ", ".join(missing_config) +
        ". Please set these in your `.env` file (local) or Streamlit secrets (deployed)."
    )
    st.stop()

try:
    with st.spinner("Reading latest data from monday.com..."):
        deals_df, wo_df, deals_report, wo_report = load_data()
except MondayAPIError as e:
    st.error(f"I couldn't retrieve the latest monday.com data. {e}")
    st.stop()
except Exception:
    st.error("Something unexpected happened while loading data. Please try refreshing the page.")
    st.stop()

if deals_df.empty and wo_df.empty:
    st.warning("Both boards appear to be empty. Please check your monday.com boards have data.")
    st.stop()

# ---------------------------------------------------------------------------
# KPI readout strip (real numbers, same functions the chat agent calls)
# ---------------------------------------------------------------------------
summary = analytics.executive_summary(deals_df, wo_df)
pipeline = summary["active_pipeline"]
weighted = summary["weighted_pipeline"]
won = summary["won_revenue"]
attention = summary["deals_needing_attention"]
wo_status = summary["work_order_status"]
delayed = summary["delayed_projects"]

kpi_html = '<div class="kpi-row">'
kpi_html += kpi_card_html("Active Pipeline", fmt_currency(pipeline["total_value"]), f'{pipeline["deal_count"]} open deals')
kpi_html += kpi_card_html("Weighted Pipeline", fmt_currency(weighted["weighted_total"]), "prob-adjusted", tone="amber")
kpi_html += kpi_card_html("Won Revenue", fmt_currency(won["total_value"]), f'{won["deal_count"]} won deals', tone="green")
kpi_html += kpi_card_html("Needs Attention", str(attention["overdue_count"] + attention["stale_count"]), "overdue + stale deals", tone="amber")
kpi_html += kpi_card_html("Delayed Projects", str(delayed["count"]), f'of {wo_status["total_work_orders"]} work orders', tone="red")
kpi_html += "</div>"
st.markdown(kpi_html, unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Sidebar: data quality + charts + quick questions
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown('<p class="deck-section-label">Data Quality</p>', unsafe_allow_html=True)
    with st.expander("📊 Cleaning report", expanded=False):
        for line in deals_report.summary_lines():
            st.markdown(f'<div class="caveat-strip">{line}</div>', unsafe_allow_html=True)
        for line in wo_report.summary_lines():
            st.markdown(f'<div class="caveat-strip">{line}</div>', unsafe_allow_html=True)

    st.markdown('<p class="deck-section-label">Telemetry</p>', unsafe_allow_html=True)

    stage_breakdown = analytics.pipeline_by_dimension(deals_df, "deal_stage_clean")
    if stage_breakdown.get("breakdown"):
        bdf = pd.DataFrame(stage_breakdown["breakdown"])
        fig = go.Figure(go.Bar(
            x=bdf["total_value"], y=bdf["deal_stage_clean"], orientation="h",
            marker_color=CHART_COLORS[0], text=bdf["deal_count"], textposition="outside",
        ))
        st.plotly_chart(empty_plot_layout(fig, "PIPELINE BY STAGE (₹)"), use_container_width=True, config={"displayModeBar": False})

    if wo_status.get("breakdown"):
        labels = list(wo_status["breakdown"].keys())
        values = list(wo_status["breakdown"].values())
        fig2 = go.Figure(go.Pie(labels=labels, values=values, hole=0.55,
                                 marker=dict(colors=CHART_COLORS), textfont=dict(size=10)))
        st.plotly_chart(empty_plot_layout(fig2, "WORK ORDER STATUS"), use_container_width=True, config={"displayModeBar": False})

    st.markdown('<p class="deck-section-label">Quick Questions</p>', unsafe_allow_html=True)
    quick_questions = [
        "Give me an executive summary",
        "How is our pipeline looking this quarter?",
        "Which deals need attention?",
        "Which projects are delayed?",
        "Pipeline by sector",
    ]
    for q in quick_questions:
        if st.button(q, key=f"quick_{q}", use_container_width=True):
            st.session_state["pending_question"] = q

# ---------------------------------------------------------------------------
# Main area: tabs
# ---------------------------------------------------------------------------
tab_chat, tab_leadership = st.tabs(["💬  Ask the Agent", "📋  Leadership Update"])

with tab_chat:
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    pending = st.session_state.pop("pending_question", None)
    question = st.chat_input("Ask a question, e.g. 'How is our pipeline looking this quarter?'")
    question = question or pending

    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        history_texts = [f"{m['role']}: {m['content']}" for m in st.session_state.messages[:-1]]

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                try:
                    result = answer_question(question, history_texts, deals_df, wo_df)
                    answer_text = result["text"]
                except AgentError as e:
                    answer_text = f"⚠️ {e}"
                except Exception:
                    answer_text = (
                        "⚠️ Something went wrong while analyzing that question. "
                        "Please try again or rephrase it."
                    )
            st.markdown(answer_text)

        st.session_state.messages.append({"role": "assistant", "content": answer_text})

with tab_leadership:
    st.markdown(
        "Generates a forwardable digest from the **same verified metrics** used in the "
        "dashboard above — Gemini only formats the numbers into prose, it never computes them. "
        "See *Interpretation of 'leadership updates'* in `DECISION_LOG.md`."
    )
    if st.button("⚡ Generate leadership update", type="primary"):
        with st.spinner("Compiling verified metrics into a digest..."):
            try:
                update = generate_leadership_update(deals_df, wo_df)
                st.session_state["leadership_update"] = update["text"]
            except AgentError as e:
                st.error(str(e))

    if st.session_state.get("leadership_update"):
        st.markdown("---")
        st.markdown(st.session_state["leadership_update"])
        st.download_button(
            "⬇️ Download as Markdown",
            data=st.session_state["leadership_update"],
            file_name="skylark_leadership_update.md",
            mime="text/markdown",
        )
