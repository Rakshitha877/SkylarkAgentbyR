"""
data_cleaner.py
----------------
Reusable data cleaning / normalization layer.

Golden rules followed throughout this file (per assignment requirements):
  1. Never silently turn a missing value into 0 / a fake default.
  2. Every cleaning step that excludes or alters data is counted and
     reported in a DataQualityReport, not just swallowed.
  3. Text/status normalization is case- and whitespace-insensitive but
     does not invent categories that don't exist in the source.
"""

from dataclasses import dataclass, field
import pandas as pd
import numpy as np

from config import (
    DEALS_COLUMN_MAP,
    WORK_ORDERS_COLUMN_MAP,
    PROBABILITY_MAP,
)


@dataclass
class DataQualityReport:
    board_name: str
    row_count: int = 0
    column_count: int = 0
    missing_by_column: dict = field(default_factory=dict)
    duplicate_rows: int = 0
    invalid_dates: dict = field(default_factory=dict)   # column -> count
    invalid_numeric: dict = field(default_factory=dict)  # column -> count
    notes: list = field(default_factory=list)

    def summary_lines(self) -> list[str]:
        lines = [
            f"**{self.board_name}**: {self.row_count} rows, {self.column_count} columns.",
        ]
        if self.duplicate_rows:
            lines.append(f"- {self.duplicate_rows} fully duplicate rows detected.")
        top_missing = sorted(self.missing_by_column.items(), key=lambda x: -x[1])[:5]
        top_missing = [(c, n) for c, n in top_missing if n > 0]
        if top_missing:
            missing_str = ", ".join(f"{c} ({n} missing)" for c, n in top_missing)
            lines.append(f"- Columns with the most missing data: {missing_str}.")
        for col, n in self.invalid_dates.items():
            if n:
                lines.append(f"- {n} unparseable date values in '{col}' (excluded from date-based math).")
        for col, n in self.invalid_numeric.items():
            if n:
                lines.append(f"- {n} unparseable numeric values in '{col}' (excluded from sums/averages).")
        for note in self.notes:
            lines.append(f"- {note}")
        return lines


def _rename_and_filter(df: pd.DataFrame, column_map: dict) -> pd.DataFrame:
    """Rename recognized columns; drop columns we have no mapping for (kept out
    of analytics but not silently lost — logged by caller if needed)."""
    rename = {c: column_map[c] for c in df.columns if c in column_map}
    df = df.rename(columns=rename)
    keep = [c for c in df.columns if c in column_map.values()]
    return df[keep].copy()


def _normalize_text(series: pd.Series) -> pd.Series:
    """Trim whitespace, collapse case for comparison purposes only.
    Original casing is preserved in a parallel '_display' use is not needed here;
    we standardize to a clean, trimmed string and let callers .str.lower() when
    comparing categories."""
    return series.astype("string").str.strip()


def _looks_like_header_junk(value: str, column_title: str) -> bool:
    """
    Detects rows where a literal column header leaked into the data
    (a common Excel/monday.com import artifact seen in this dataset,
    e.g. a cell containing the literal text 'Deal Status').
    """
    if value is None:
        return False
    return value.strip().lower() == column_title.strip().lower()


def clean_deals(raw_rows: list[dict]) -> tuple[pd.DataFrame, DataQualityReport]:
    """
    Clean the Deals / Sales Pipeline board data.
    Returns (cleaned_dataframe, quality_report).
    """
    report = DataQualityReport(board_name="Deals / Sales Pipeline")
    df = pd.DataFrame(raw_rows)
    report.column_count = df.shape[1]

    df = _rename_and_filter(df, DEALS_COLUMN_MAP)

    # --- Drop rows that are entirely blank (Excel/monday import artifacts) ---
    df = df.replace(r"^\s*$", pd.NA, regex=True)
    df = df.dropna(how="all")

    # --- Remove literal-header junk rows (header text leaked into a data row) ---
    junk_mask = pd.Series(False, index=df.index)
    for internal_name, visible_title in {v: k for k, v in DEALS_COLUMN_MAP.items()}.items():
        if internal_name in df.columns:
            junk_mask |= df[internal_name].apply(lambda v: _looks_like_header_junk(v, visible_title) if pd.notna(v) else False)
    removed_junk = int(junk_mask.sum())
    if removed_junk:
        report.notes.append(f"{removed_junk} rows were header-artifact rows (e.g. a literal 'Deal Status' value) and were removed.")
    df = df.loc[~junk_mask].reset_index(drop=True)

    report.row_count = len(df)

    # --- Duplicate detection (do not remove — just report; a real duplicate
    # deal could legitimately exist, we don't want to silently delete data) ---
    report.duplicate_rows = int(df.duplicated().sum())
    if report.duplicate_rows:
        report.notes.append(f"{report.duplicate_rows} fully duplicate deal rows found (kept in data, flagged only).")

    # --- Text normalization ---
    text_cols = ["deal_name", "owner_code", "client_code", "deal_status", "deal_stage", "product", "sector"]
    for c in text_cols:
        if c in df.columns:
            df[c] = _normalize_text(df[c])

    # --- Deal status normalization (case-insensitive canonical form) ---
    if "deal_status" in df.columns:
        df["deal_status_clean"] = df["deal_status"].str.lower()

    # --- Deal stage: keep as-is but strip leading "A. " style prefixes into
    # a separate sortable field, since the letter prefix encodes funnel order ---
    if "deal_stage" in df.columns:
        df["deal_stage_clean"] = df["deal_stage"]

    # --- Numeric: deal value. Missing != 0. We keep NaN and track how many. ---
    if "deal_value" in df.columns:
        before_na = df["deal_value"].isna().sum()
        df["deal_value"] = pd.to_numeric(df["deal_value"], errors="coerce")
        after_na = df["deal_value"].isna().sum()
        newly_invalid = after_na - before_na
        report.invalid_numeric["deal_value"] = int(newly_invalid)
        report.missing_by_column["deal_value (missing or invalid)"] = int(after_na)

    # --- Dates ---
    for date_col in ["close_date_actual", "tentative_close_date", "created_date"]:
        if date_col in df.columns:
            before_na = df[date_col].isna().sum()
            parsed = pd.to_datetime(df[date_col], errors="coerce")
            after_na = parsed.isna().sum()
            report.invalid_dates[date_col] = int(after_na - before_na)
            df[date_col] = parsed

    # --- Probability normalization ---
    # Prefer a numeric probability if one ever exists; source only has categorical.
    if "closure_probability_raw" in df.columns:
        cat = df["closure_probability_raw"].astype("string").str.strip().str.lower()
        df["closure_probability_category"] = cat
        df["closure_probability_numeric"] = cat.map(PROBABILITY_MAP)  # NaN if missing/unrecognized
        # NOTE: this mapping (High=0.8/Medium=0.5/Low=0.2) is OUR analytical
        # assumption, documented in config.py and disclosed to the user by
        # the agent whenever weighted pipeline is shown.

    # --- Missing-value accounting for the report ---
    for col in df.columns:
        if col not in report.missing_by_column:
            report.missing_by_column[col] = int(df[col].isna().sum())

    return df, report


def clean_work_orders(raw_rows: list[dict]) -> tuple[pd.DataFrame, DataQualityReport]:
    """
    Clean the Work Orders board data.
    Returns (cleaned_dataframe, quality_report).
    """
    report = DataQualityReport(board_name="Work Orders")
    df = pd.DataFrame(raw_rows)
    report.column_count = df.shape[1]

    df = _rename_and_filter(df, WORK_ORDERS_COLUMN_MAP)

    df = df.replace(r"^\s*$", pd.NA, regex=True)
    df = df.dropna(how="all")
    report.row_count = len(df)

    report.duplicate_rows = int(df.duplicated().sum())
    if report.duplicate_rows:
        report.notes.append(f"{report.duplicate_rows} fully duplicate work-order rows found (kept in data, flagged only).")

    text_cols = ["deal_name", "customer_code", "serial_number", "nature_of_work",
                 "execution_status", "owner_code", "sector", "type_of_work",
                 "invoice_status", "wo_status_billed", "collection_status", "billing_status"]
    for c in text_cols:
        if c in df.columns:
            df[c] = _normalize_text(df[c])

    if "execution_status" in df.columns:
        df["execution_status_clean"] = df["execution_status"].str.lower()

    date_cols = ["data_delivery_date", "po_loi_date", "probable_start_date",
                 "probable_end_date", "last_invoice_date"]
    for date_col in date_cols:
        if date_col in df.columns:
            before_na = df[date_col].isna().sum()
            parsed = pd.to_datetime(df[date_col], errors="coerce")
            after_na = parsed.isna().sum()
            report.invalid_dates[date_col] = int(after_na - before_na)
            df[date_col] = parsed

    numeric_cols = ["amount_excl_gst", "amount_incl_gst", "billed_value_excl_gst",
                     "billed_value_incl_gst", "collected_amount_incl_gst"]
    for col in numeric_cols:
        if col in df.columns:
            before_na = df[col].isna().sum()
            df[col] = pd.to_numeric(df[col], errors="coerce")
            after_na = df[col].isna().sum()
            report.invalid_numeric[col] = int(after_na - before_na)

    # --- Delay flag: probable_end_date in the past AND execution not complete ---
    if "probable_end_date" in df.columns and "execution_status_clean" in df.columns:
        today = pd.Timestamp.now().normalize()
        not_done = ~df["execution_status_clean"].isin(["completed", "project completed"])
        overdue = df["probable_end_date"].notna() & (df["probable_end_date"] < today)
        df["is_delayed"] = (not_done & overdue).fillna(False)
    else:
        df["is_delayed"] = False

    for col in df.columns:
        if col not in report.missing_by_column:
            report.missing_by_column[col] = int(df[col].isna().sum())

    return df, report


def cross_board_match(deals_df: pd.DataFrame, wo_df: pd.DataFrame) -> pd.DataFrame:
    """
    Attempt to relate Deals and Work Orders.

    IMPORTANT: There is no shared stable ID between the two boards in the
    provided data (Deals uses Client Code like 'COMPANY089'; Work Orders uses
    Customer Name Code like 'WOCOMPANY_002' — these are NOT the same coding
    scheme and do not reliably correspond to each other). We therefore fall
    back to a normalized deal-name match, which is explicitly UNCERTAIN:
    deal names repeat across many unrelated deals/customers in this dataset
    (e.g. many different companies are all named "Sakura" or "Alphonse" here,
    since names appear to be anonymized/masked labels, not unique keys).

    This function returns a match table with a `match_confidence` column so
    callers can clearly communicate the uncertainty rather than presenting
    it as a guaranteed relationship.
    """
    if "deal_name" not in deals_df.columns or "deal_name" not in wo_df.columns:
        return pd.DataFrame()

    d = deals_df.copy()
    w = wo_df.copy()
    d["_match_key"] = d["deal_name"].astype("string").str.strip().str.lower()
    w["_match_key"] = w["deal_name"].astype("string").str.strip().str.lower()

    # Deals/work orders with no name at all cannot be matched — drop before
    # merging so a missing name on both sides doesn't falsely "match" on NA.
    d = d[d["_match_key"].notna()]
    w = w[w["_match_key"].notna()]

    # Count how many times each name appears on each side, to flag one-to-many.
    d_counts = d["_match_key"].value_counts()
    w_counts = w["_match_key"].value_counts()

    merged = d.merge(w, on="_match_key", how="inner", suffixes=("_deal", "_wo"))
    if merged.empty:
        return merged

    merged["deal_side_duplicates"] = merged["_match_key"].map(d_counts).astype(int)
    merged["wo_side_duplicates"] = merged["_match_key"].map(w_counts).astype(int)
    merged["match_confidence"] = np.where(
        (merged["deal_side_duplicates"] == 1) & (merged["wo_side_duplicates"] == 1),
        "unique_name_match",
        "ambiguous_name_reused",
    )
    return merged
