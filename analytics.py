"""
analytics.py
------------
All business-metric calculations live here as plain pandas functions.
The LLM NEVER computes numbers itself — it only calls these functions
(via agent.py) and explains their verified output. This is the core
hallucination-prevention mechanism required by the assignment.

Every function returns a plain dict of results plus a "caveats" list
so uncertainty/exclusions are always explicit, never silently dropped.
"""

from __future__ import annotations
import pandas as pd
from datetime import datetime

from config import (
    ACTIVE_DEAL_STATUSES,
    WON_DEAL_STATUSES,
    ONGOING_EXECUTION_STATUSES,
    DELAYED_EXECUTION_STATUSES,
)


# ---------------------------------------------------------------------------
# Time / quarter helpers
# ---------------------------------------------------------------------------

def get_quarter_bounds(year: int, quarter: int) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Calendar quarter bounds (assumption documented in config.QUARTER_CONVENTION)."""
    start_month = (quarter - 1) * 3 + 1
    start = pd.Timestamp(year=year, month=start_month, day=1)
    end = (start + pd.DateOffset(months=3)) - pd.Timedelta(days=1)
    return start, end


def resolve_time_range(time_filter: dict | None) -> tuple[pd.Timestamp | None, pd.Timestamp | None, str]:
    """
    Convert a structured time filter (from Gemini's intent extraction) into
    concrete start/end timestamps. Returns (start, end, label_for_humans).
    time_filter examples: {"type": "this_quarter"}, {"type": "quarter", "year": 2026, "quarter": 1},
    {"type": "this_month"}, {"type": "ytd"}, {"type": "none"}
    """
    now = pd.Timestamp.now()
    if not time_filter or time_filter.get("type") in (None, "none", "all_time"):
        return None, None, "all time"

    t = time_filter.get("type")

    if t == "this_quarter":
        q = (now.month - 1) // 3 + 1
        start, end = get_quarter_bounds(now.year, q)
        return start, end, f"Q{q} {now.year} (calendar quarter)"

    if t == "last_quarter":
        q = (now.month - 1) // 3 + 1
        year, q = (now.year - 1, 4) if q == 1 else (now.year, q - 1)
        start, end = get_quarter_bounds(year, q)
        return start, end, f"Q{q} {year} (calendar quarter)"

    if t == "quarter" and time_filter.get("year") and time_filter.get("quarter"):
        y, q = int(time_filter["year"]), int(time_filter["quarter"])
        start, end = get_quarter_bounds(y, q)
        return start, end, f"Q{q} {y} (calendar quarter)"

    if t == "this_month":
        start = now.replace(day=1)
        end = (start + pd.DateOffset(months=1)) - pd.Timedelta(days=1)
        return start, end, f"{now.strftime('%B %Y')}"

    if t == "next_month":
        start = (now.replace(day=1) + pd.DateOffset(months=1))
        end = (start + pd.DateOffset(months=1)) - pd.Timedelta(days=1)
        return start, end, f"{start.strftime('%B %Y')}"

    if t == "ytd":
        start = pd.Timestamp(year=now.year, month=1, day=1)
        return start, now, f"Year to date {now.year}"

    return None, None, "all time"


# ---------------------------------------------------------------------------
# Pipeline / deals analytics
# ---------------------------------------------------------------------------

def _apply_date_filter(df: pd.DataFrame, date_col: str, start, end) -> tuple[pd.DataFrame, int]:
    """Filter df by [start, end] on date_col. Returns (filtered_df, excluded_missing_date_count)."""
    if start is None and end is None:
        return df, 0
    missing = df[date_col].isna().sum()
    filtered = df[df[date_col].notna() & (df[date_col] >= start) & (df[date_col] <= end)]
    return filtered, int(missing)


def total_active_pipeline(deals_df: pd.DataFrame, time_filter: dict | None = None) -> dict:
    start, end, label = resolve_time_range(time_filter)
    active = deals_df[deals_df["deal_status_clean"].isin(ACTIVE_DEAL_STATUSES)]

    caveats = []
    if start is not None:
        active, excluded = _apply_date_filter(active, "tentative_close_date", start, end)
        if excluded:
            caveats.append(f"{excluded} open deals have no tentative close date and were excluded from the {label} filter.")

    missing_value = active["deal_value"].isna().sum()
    if missing_value:
        caveats.append(f"{missing_value} open deals have no recorded deal value and are excluded from the pipeline total (not treated as ₹0).")

    total = active["deal_value"].sum(skipna=True)
    return {
        "metric": "total_active_pipeline",
        "time_range_label": label,
        "total_value": float(total),
        "deal_count": int(len(active)),
        "deals_missing_value": int(missing_value),
        "caveats": caveats,
    }


def weighted_pipeline(deals_df: pd.DataFrame, time_filter: dict | None = None) -> dict:
    start, end, label = resolve_time_range(time_filter)
    active = deals_df[deals_df["deal_status_clean"].isin(ACTIVE_DEAL_STATUSES)]

    caveats = [
        "Weighted pipeline uses an ASSUMED probability mapping (High=0.8, Medium=0.5, Low=0.2) "
        "since no numeric probability field exists in the source data. This is an analytical "
        "estimate, not an official Skylark Drones definition."
    ]
    if start is not None:
        active, excluded = _apply_date_filter(active, "tentative_close_date", start, end)
        if excluded:
            caveats.append(f"{excluded} open deals had no tentative close date and were excluded from the {label} filter.")

    no_prob = active["closure_probability_numeric"].isna().sum()
    no_value = active["deal_value"].isna().sum()
    if no_prob:
        caveats.append(f"{no_prob} open deals have no usable probability category and were excluded from the weighted total.")
    if no_value:
        caveats.append(f"{no_value} open deals have no deal value and were excluded from the weighted total.")

    usable = active.dropna(subset=["deal_value", "closure_probability_numeric"])
    weighted_total = (usable["deal_value"] * usable["closure_probability_numeric"]).sum()

    return {
        "metric": "weighted_pipeline",
        "time_range_label": label,
        "weighted_total": float(weighted_total),
        "deals_used": int(len(usable)),
        "deals_excluded": int(len(active) - len(usable)),
        "caveats": caveats,
    }


def won_revenue(deals_df: pd.DataFrame, time_filter: dict | None = None) -> dict:
    start, end, label = resolve_time_range(time_filter)
    won = deals_df[deals_df["deal_status_clean"].isin(WON_DEAL_STATUSES)]

    caveats = []
    if start is not None:
        won, excluded = _apply_date_filter(won, "close_date_actual", start, end)
        if excluded:
            caveats.append(f"{excluded} won deals have no actual close date and were excluded from the {label} filter.")

    missing_value = won["deal_value"].isna().sum()
    if missing_value:
        caveats.append(f"{missing_value} won deals have no recorded value and are excluded from the revenue total.")

    total = won["deal_value"].sum(skipna=True)
    return {
        "metric": "won_revenue",
        "time_range_label": label,
        "total_value": float(total),
        "deal_count": int(len(won)),
        "caveats": caveats,
    }


def pipeline_by_dimension(deals_df: pd.DataFrame, dimension: str, time_filter: dict | None = None) -> dict:
    """dimension: one of 'deal_stage_clean', 'owner_code', 'product', 'sector'"""
    start, end, label = resolve_time_range(time_filter)
    active = deals_df[deals_df["deal_status_clean"].isin(ACTIVE_DEAL_STATUSES)]

    caveats = []
    if start is not None:
        active, excluded = _apply_date_filter(active, "tentative_close_date", start, end)
        if excluded:
            caveats.append(f"{excluded} open deals had no tentative close date and were excluded from the {label} filter.")

    if dimension not in active.columns:
        return {"metric": "pipeline_by_dimension", "error": f"Dimension '{dimension}' not found in data.", "caveats": caveats}

    missing_dim = active[dimension].isna().sum()
    if missing_dim:
        caveats.append(f"{missing_dim} open deals have no value for '{dimension}' and are grouped under 'Unspecified'.")

    grp = active.copy()
    grp[dimension] = grp[dimension].fillna("Unspecified")
    breakdown = (
        grp.groupby(dimension)["deal_value"]
        .agg(total_value="sum", deal_count="count")
        .sort_values("total_value", ascending=False)
        .reset_index()
    )

    return {
        "metric": "pipeline_by_dimension",
        "dimension": dimension,
        "time_range_label": label,
        "breakdown": breakdown.to_dict(orient="records"),
        "caveats": caveats,
    }


def deals_needing_attention(deals_df: pd.DataFrame) -> dict:
    """
    Heuristic: open deals with (a) a tentative close date already in the past,
    or (b) no activity signal (no value AND no probability) — both are
    surfaced as flags, not hidden.
    """
    active = deals_df[deals_df["deal_status_clean"].isin(ACTIVE_DEAL_STATUSES)]
    today = pd.Timestamp.now().normalize()

    overdue = active[active["tentative_close_date"].notna() & (active["tentative_close_date"] < today)]
    stale = active[active["deal_value"].isna() & active["closure_probability_numeric"].isna()]

    caveats = [
        "'Overdue' means the tentative close date has already passed while the deal is still marked Open.",
        "'Stale/unclear' means the deal has neither a recorded value nor a probability — it may be an early-stage or poorly-updated record.",
    ]

    return {
        "metric": "deals_needing_attention",
        "overdue_count": int(len(overdue)),
        "overdue_deals": overdue[["deal_name", "owner_code", "tentative_close_date", "deal_value"]].to_dict(orient="records"),
        "stale_count": int(len(stale)),
        "stale_deals": stale[["deal_name", "owner_code", "deal_stage_clean"]].to_dict(orient="records"),
        "caveats": caveats,
    }


# ---------------------------------------------------------------------------
# Work order analytics
# ---------------------------------------------------------------------------

def work_order_status_breakdown(wo_df: pd.DataFrame) -> dict:
    counts = wo_df["execution_status"].fillna("Unspecified").value_counts().to_dict()
    missing = int(wo_df["execution_status"].isna().sum())
    caveats = []
    if missing:
        caveats.append(f"{missing} work orders have no recorded execution status and are counted as 'Unspecified'.")
    return {
        "metric": "work_order_status_breakdown",
        "breakdown": counts,
        "total_work_orders": int(len(wo_df)),
        "caveats": caveats,
    }


def ongoing_work_orders(wo_df: pd.DataFrame) -> dict:
    mask = wo_df["execution_status_clean"].isin(ONGOING_EXECUTION_STATUSES)
    ongoing = wo_df[mask]
    return {
        "metric": "ongoing_work_orders",
        "count": int(len(ongoing)),
        "work_orders": ongoing[["deal_name", "customer_code", "execution_status", "probable_end_date"]].to_dict(orient="records"),
        "caveats": [],
    }


def delayed_projects(wo_df: pd.DataFrame) -> dict:
    delayed = wo_df[wo_df["is_delayed"]]
    caveats = [
        "A project is flagged 'delayed' if its Probable End Date has already passed and "
        "its Execution Status is not 'Completed' / 'Project Completed'. Rows with no "
        "Probable End Date cannot be evaluated and are excluded from this check.",
    ]
    no_end_date = wo_df["probable_end_date"].isna().sum()
    if no_end_date:
        caveats.append(f"{no_end_date} work orders have no Probable End Date and could not be checked for delay.")

    return {
        "metric": "delayed_projects",
        "count": int(len(delayed)),
        "projects": delayed[["deal_name", "customer_code", "execution_status", "probable_end_date"]].to_dict(orient="records"),
        "caveats": caveats,
    }


# ---------------------------------------------------------------------------
# Cross-board analytics
# ---------------------------------------------------------------------------

def cross_board_summary(matched_df: pd.DataFrame) -> dict:
    if matched_df.empty:
        return {
            "metric": "cross_board_summary",
            "matched_count": 0,
            "caveats": ["No matches could be made between Deals and Work Orders (no shared identifier and no overlapping deal names found)."],
        }

    unique_matches = matched_df[matched_df["match_confidence"] == "unique_name_match"]
    ambiguous_matches = matched_df[matched_df["match_confidence"] == "ambiguous_name_reused"]

    caveats = [
        "There is no shared unique ID between the Deals and Work Orders boards in the source "
        "data — matches are made on normalized deal name only, which is an UNCERTAIN join. "
        "Deal names repeat across unrelated records in this dataset, so 'ambiguous' matches "
        "below should not be treated as confirmed relationships.",
    ]

    return {
        "metric": "cross_board_summary",
        "matched_count": int(len(matched_df)),
        "confident_matches": int(len(unique_matches)),
        "ambiguous_matches": int(len(ambiguous_matches)),
        "caveats": caveats,
    }


# ---------------------------------------------------------------------------
# Executive summary (combines several metrics)
# ---------------------------------------------------------------------------

def executive_summary(deals_df: pd.DataFrame, wo_df: pd.DataFrame) -> dict:
    pipeline = total_active_pipeline(deals_df)
    weighted = weighted_pipeline(deals_df)
    won = won_revenue(deals_df)
    attention = deals_needing_attention(deals_df)
    wo_status = work_order_status_breakdown(wo_df)
    delayed = delayed_projects(wo_df)

    return {
        "metric": "executive_summary",
        "active_pipeline": pipeline,
        "weighted_pipeline": weighted,
        "won_revenue": won,
        "deals_needing_attention": attention,
        "work_order_status": wo_status,
        "delayed_projects": delayed,
    }
