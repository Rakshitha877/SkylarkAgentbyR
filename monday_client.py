"""
monday_client.py
-----------------
Thin wrapper around monday.com's GraphQL API (v2).

Responsibilities:
  - Authenticate using the API token (never hardcoded, read from config)
  - Discover a board's schema (column titles + ids) dynamically
  - Fetch ALL items from a board with cursor-based pagination
  - Convert monday.com's item/column-value structure into a plain
    list-of-dicts (raw, uncleaned) keyed by *visible column title*

This module is strictly READ-ONLY: it only ever sends GraphQL `query`
operations, never `mutation`. That satisfies the "must not modify monday.com
data" requirement structurally, not just by convention.
"""

import requests
from typing import Any

from config import MONDAY_API_URL, MONDAY_API_TOKEN


class MondayAPIError(Exception):
    """Raised when monday.com's API returns an error or is unreachable."""
    pass


def _headers() -> dict:
    if not MONDAY_API_TOKEN:
        raise MondayAPIError(
            "No monday.com API token configured. Set MONDAY_API_TOKEN in your "
            "environment or Streamlit secrets."
        )
    return {
        "Authorization": MONDAY_API_TOKEN,
        "Content-Type": "application/json",
        "API-Version": "2024-10",
    }


def _run_query(query: str, variables: dict | None = None) -> dict:
    """Execute a GraphQL query against monday.com and return the 'data' payload."""
    try:
        response = requests.post(
            MONDAY_API_URL,
            json={"query": query, "variables": variables or {}},
            headers=_headers(),
            timeout=30,
        )
    except requests.exceptions.RequestException as e:
        raise MondayAPIError(f"Could not reach monday.com: {e}") from e

    if response.status_code == 401:
        raise MondayAPIError("Authentication failed. Check your MONDAY_API_TOKEN.")
    if response.status_code != 200:
        raise MondayAPIError(f"monday.com API returned HTTP {response.status_code}: {response.text[:300]}")

    payload = response.json()
    if "errors" in payload:
        raise MondayAPIError(f"monday.com API error: {payload['errors']}")
    if "data" not in payload:
        raise MondayAPIError("monday.com API returned an unexpected response with no data.")
    return payload["data"]


def get_board_schema(board_id: str) -> list[dict]:
    """
    Return the list of columns for a board: [{"id": ..., "title": ..., "type": ...}, ...]
    Used so we can map monday's internal column ids to human-readable titles,
    since IDs are not guaranteed to be stable or predictable.
    """
    query = """
    query ($boardId: [ID!]) {
        boards(ids: $boardId) {
            id
            name
            columns {
                id
                title
                type
            }
        }
    }
    """
    data = _run_query(query, {"boardId": [str(board_id)]})
    boards = data.get("boards") or []
    if not boards:
        raise MondayAPIError(f"Board {board_id} not found or not accessible with this token.")
    return boards[0]["columns"]


def fetch_all_items(board_id: str) -> list[dict[str, Any]]:
    """
    Fetch every item on a board, following cursor-based pagination
    (monday.com returns a max of ~500 items per page).

    Returns a list of dicts, one per item, keyed by the VISIBLE column title
    (plus a special "name" key for the item's own title). Values are the raw
    text monday.com returns for each column (column_values[].text) — cleaning
    happens later in data_cleaner.py, not here.
    """
    columns = get_board_schema(board_id)
    id_to_title = {col["id"]: col["title"] for col in columns}

    items: list[dict[str, Any]] = []
    cursor = None

    query = """
    query ($boardId: [ID!], $cursor: String) {
        boards(ids: $boardId) {
            items_page(limit: 100, cursor: $cursor) {
                cursor
                items {
                    id
                    name
                    column_values {
                        id
                        text
                    }
                }
            }
        }
    }
    """

    while True:
        data = _run_query(query, {"boardId": [str(board_id)], "cursor": cursor})
        boards = data.get("boards") or []
        if not boards:
            raise MondayAPIError(f"Board {board_id} not found or not accessible with this token.")

        items_page = boards[0]["items_page"]
        for item in items_page["items"]:
            row: dict[str, Any] = {"name": item["name"]}
            for cv in item["column_values"]:
                title = id_to_title.get(cv["id"], cv["id"])
                row[title] = cv["text"]
            items.append(row)

        cursor = items_page.get("cursor")
        if not cursor:
            break

    if not items:
        # Not an error — an empty board is valid, but callers need to know.
        pass

    return items
