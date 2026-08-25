"""
config.py
---------
Central place for:
  - Reading secrets/env vars (never hardcoded)
  - Column name mappings (visible monday.com column name -> our internal name)
  - Documented assumptions (e.g. probability mapping)

Why a mapping layer? monday.com column IDs (like "text_mkr2h3a1") are NOT
human-readable and can differ between boards even if the visible title is
the same. We match on the *visible column title* returned by monday's
schema query, then map that title to an internal name our code uses.
If Skylark renames a column later, only this file needs to change.
"""

import os
from dotenv import load_dotenv

# Load variables from a local .env file if present (no-op if it doesn't exist,
# and harmless on Streamlit Cloud where secrets come from st.secrets instead).
load_dotenv()

try:
    import streamlit as st
    _HAS_STREAMLIT_SECRETS = True
except ImportError:
    _HAS_STREAMLIT_SECRETS = False


def get_secret(name: str, default: str | None = None) -> str | None:
    """
    Read a secret from environment variables first (local .env via python-dotenv),
    falling back to Streamlit secrets (used on Streamlit Community Cloud).
    Never hardcode secrets in source — this is the only place they're read from.
    """
    value = os.environ.get(name)
    if value:
        return value
    if _HAS_STREAMLIT_SECRETS:
        try:
            return st.secrets.get(name, default)
        except Exception:
            return default
    return default


# ---------------------------------------------------------------------------
# Secrets / environment variables
# ---------------------------------------------------------------------------
MONDAY_API_TOKEN = get_secret("MONDAY_API_TOKEN")
GEMINI_API_KEY = get_secret("GEMINI_API_KEY")
DEALS_BOARD_ID = get_secret("DEALS_BOARD_ID")
WORK_ORDERS_BOARD_ID = get_secret("WORK_ORDERS_BOARD_ID")

MONDAY_API_URL = "https://api.monday.com/v2"
GEMINI_MODEL_NAME = "gemini-3.6-flash"

# ---------------------------------------------------------------------------
# Column mapping: visible monday.com column title -> internal field name
# ---------------------------------------------------------------------------
# NOTE: These titles come directly from the two provided Excel files, which
# will become the visible column titles when imported into monday.com boards.
# If the real monday.com board uses slightly different titles, update the
# dictionaries below — nothing else in the codebase needs to change.

DEALS_COLUMN_MAP = {
    "Deal Name": "deal_name",
    "Owner code": "owner_code",
    "Client Code": "client_code",
    "Deal Status": "deal_status",
    "Close Date (A)": "close_date_actual",
    "Closure Probability": "closure_probability_raw",
    "Masked Deal value": "deal_value",
    "Tentative Close Date": "tentative_close_date",
    "Deal Stage": "deal_stage",
    "Product deal": "product",
    "Sector/service": "sector",
    "Created Date": "created_date",
    # Also allow the raw monday.com "name" column for the item's own title
    "name": "deal_name",
}

WORK_ORDERS_COLUMN_MAP = {
    "Deal name masked": "deal_name",
    "Customer Name Code": "customer_code",
    "Serial #": "serial_number",
    "Nature of Work": "nature_of_work",
    "Last executed month of recurring project": "last_executed_month",
    "Execution Status": "execution_status",
    "Data Delivery Date": "data_delivery_date",
    "Date of PO/LOI": "po_loi_date",
    "Document Type": "document_type",
    "Probable Start Date": "probable_start_date",
    "Probable End Date": "probable_end_date",
    "BD/KAM Personnel code": "owner_code",
    "Sector": "sector",
    "Type of Work": "type_of_work",
    "Is any Skylark software platform part of the client deliverables in this deal?": "software_platform",
    "Last invoice date": "last_invoice_date",
    "latest invoice no.": "latest_invoice_no",
    "Amount in Rupees (Excl of GST) (Masked)": "amount_excl_gst",
    "Amount in Rupees (Incl of GST) (Masked)": "amount_incl_gst",
    "Billed Value in Rupees (Excl of GST.) (Masked)": "billed_value_excl_gst",
    "Billed Value in Rupees (Incl of GST.) (Masked)": "billed_value_incl_gst",
    "Collected Amount in Rupees (Incl of GST.) (Masked)": "collected_amount_incl_gst",
    "Invoice Status": "invoice_status",
    "WO Status (billed)": "wo_status_billed",
    "Collection status": "collection_status",
    "Billing Status": "billing_status",
    "name": "deal_name",
}

# ---------------------------------------------------------------------------
# Documented assumptions (surfaced to the user, never silent)
# ---------------------------------------------------------------------------

# ASSUMPTION: The source data has no numeric win-probability column, only
# categorical High/Medium/Low. This mapping is an analytical convenience
# WE are defining for weighted-pipeline math — it is NOT an official
# Skylark Drones probability definition. Always disclose this when used.
PROBABILITY_MAP = {
    "high": 0.8,
    "medium": 0.5,
    "low": 0.2,
}

# Deal statuses that count as "active" / open pipeline (excludes Won/Dead/On Hold)
ACTIVE_DEAL_STATUSES = {"open"}
WON_DEAL_STATUSES = {"won"}
DEAD_DEAL_STATUSES = {"dead"}

# Work order execution statuses considered "ongoing" for operational metrics
ONGOING_EXECUTION_STATUSES = {"ongoing", "executed until current month", "partial completed"}
DELAYED_EXECUTION_STATUSES = {"pause / struck", "not started"}

# ASSUMPTION: Calendar quarters (Jan-Mar, Apr-Jun, Jul-Sep, Oct-Dec) are used,
# NOT a fiscal year definition, since no fiscal year convention was specified
# in the provided data or assignment brief.
QUARTER_CONVENTION = "calendar"
