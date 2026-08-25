"""
agent.py
--------
Orchestrates the required pipeline:

    User Question -> Gemini (intent) -> Python analytics -> Gemini (explain) -> Answer

This file contains NO business math itself — it only routes between Gemini
and the functions in analytics.py. All error handling for LLM failures lives
here so app.py stays simple.
"""

import json
import pandas as pd
from google import genai

from config import GEMINI_API_KEY, GEMINI_MODEL_NAME
import analytics
from prompts import (
    INTENT_PROMPT_TEMPLATE,
    EXPLAIN_PROMPT_TEMPLATE,
    AVAILABLE_METRICS_DESCRIPTION,
    LEADERSHIP_UPDATE_PROMPT_TEMPLATE,
)
from data_cleaner import cross_board_match


class AgentError(Exception):
    """User-facing error — message is safe to show directly."""
    pass


def _get_client() -> genai.Client:
    if not GEMINI_API_KEY:
        raise AgentError("Gemini API key is not configured. Please set GEMINI_API_KEY.")
    return genai.Client(api_key=GEMINI_API_KEY)


def _call_gemini(prompt: str) -> str:
    try:
        client = _get_client()
        response = client.models.generate_content(
            model=GEMINI_MODEL_NAME,
            contents=prompt,
        )
        if not response or not response.text:
            raise AgentError("The AI model returned an empty response. Please try rephrasing your question.")
        return response.text.strip()
    except AgentError:
        raise
    except Exception as e:
        raise AgentError(
            "I couldn't reach the AI model right now (it may be rate-limited or temporarily "
            "unavailable). Please try again in a moment."
        ) from e


def _parse_intent_json(raw_text: str) -> dict:
    # Strip accidental markdown fences if the model adds them anyway
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.replace("json", "", 1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        raise AgentError(
            "I had trouble understanding that question in a structured way. "
            "Could you rephrase it more specifically (e.g. mention pipeline, revenue, "
            "work orders, or a time period)?"
        )


def extract_intent(question: str, conversation_history: list[str]) -> dict:
    history_text = "\n".join(conversation_history[-6:]) if conversation_history else "(none yet)"
    prompt = INTENT_PROMPT_TEMPLATE.format(
        metrics_description=AVAILABLE_METRICS_DESCRIPTION,
        conversation_history=history_text,
        question=question,
    )
    raw = _call_gemini(prompt)
    return _parse_intent_json(raw)


def run_analytics(intent: dict, deals_df: pd.DataFrame, wo_df: pd.DataFrame) -> dict:
    metric = intent.get("metric")
    time_filter = intent.get("time_filter")
    dimension = intent.get("dimension")

    if metric == "total_active_pipeline":
        return analytics.total_active_pipeline(deals_df, time_filter)
    if metric == "weighted_pipeline":
        return analytics.weighted_pipeline(deals_df, time_filter)
    if metric == "won_revenue":
        return analytics.won_revenue(deals_df, time_filter)
    if metric == "pipeline_by_dimension":
        dim = dimension or "deal_stage_clean"
        return analytics.pipeline_by_dimension(deals_df, dim, time_filter)
    if metric == "deals_needing_attention":
        return analytics.deals_needing_attention(deals_df)
    if metric == "work_order_status_breakdown":
        return analytics.work_order_status_breakdown(wo_df)
    if metric == "ongoing_work_orders":
        return analytics.ongoing_work_orders(wo_df)
    if metric == "delayed_projects":
        return analytics.delayed_projects(wo_df)
    if metric == "cross_board_summary":
        matched = cross_board_match(deals_df, wo_df)
        return analytics.cross_board_summary(matched)
    if metric == "executive_summary":
        return analytics.executive_summary(deals_df, wo_df)

    raise AgentError(
        "I wasn't able to map that question to a supported analysis. Try asking about "
        "pipeline, revenue, deal stages, work order status, delays, or ask for an executive summary."
    )


def explain_metrics(question: str, metrics: dict) -> str:
    prompt = EXPLAIN_PROMPT_TEMPLATE.format(
        question=question,
        metrics_json=json.dumps(metrics, default=str, indent=2),
    )
    return _call_gemini(prompt)


def answer_question(question: str, conversation_history: list[str],
                     deals_df: pd.DataFrame, wo_df: pd.DataFrame) -> dict:
    """
    Full pipeline for one turn. Returns:
      {"type": "clarification", "text": "..."} or
      {"type": "answer", "text": "...", "metrics": {...}} or
      raises AgentError for user-facing failure messages.
    """
    intent = extract_intent(question, conversation_history)

    if intent.get("needs_clarification"):
        return {"type": "clarification", "text": intent["needs_clarification"]}

    if not intent.get("metric"):
        return {
            "type": "clarification",
            "text": "Could you clarify what you'd like to know — pipeline, revenue, "
                     "work orders, delays, or an executive summary?",
        }

    metrics = run_analytics(intent, deals_df, wo_df)
    explanation = explain_metrics(question, metrics)
    return {"type": "answer", "text": explanation, "metrics": metrics}


def generate_leadership_update(deals_df: pd.DataFrame, wo_df: pd.DataFrame) -> dict:
    """
    Implements the assignment's optional requirement: 'the agent should help
    prepare data for leadership updates'. Reuses the same verified
    executive_summary() metrics used elsewhere in the app (no new math, no
    new hallucination surface) and asks Gemini only to *format* them into a
    forwardable digest. Returns {"text": markdown_str, "metrics": {...}}.
    """
    metrics = analytics.executive_summary(deals_df, wo_df)
    prompt = LEADERSHIP_UPDATE_PROMPT_TEMPLATE.format(
        metrics_json=json.dumps(metrics, default=str, indent=2)
    )
    text = _call_gemini(prompt)
    return {"text": text, "metrics": metrics}
