"""Load Splitwise exports (or SplitwiseAnalytics exports) into a normalized DataFrame.

Splitwise CSV export layout::

    Date,Description,Category,Cost,Currency,<Participant1>,<Participant2>,...
    <blank line>
    2025-01-05,Supermarket,General,100.00,ILS,50.00,-50.00
    2025-01-07,Fuel,General,200.00,ILS,-100.00,100.00
    <blank line>
    2025-01-31,Total balance, , ,ILS,-50.00,50.00

Each participant column holds that person's *net* for the row:
``paid share - owed share``. A positive value means the person paid and is owed
money; the values in a row sum to 0.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import IO

import pandas as pd

from . import config

BASE_COLUMNS = ["Date", "Description", "Category", "Cost", "Currency"]

# Columns added by SplitwiseAnalytics (order used for export).
ADDED_COLUMNS = [
    "AffiliatedMonth",   # YYYY-MM the expense belongs to (user editable)
    "PaidBy",            # who actually paid (derived, user editable)
    "IsPayment",         # True for Splitwise settle-up rows
    "MainCategory",      # category level 1
    "SubCategory",       # category level 2
    "Item",              # category level 3: canonical repetitive item / merchant
    "Confidence",        # "high" / "low"
    "CategorySource",    # user / ai / rules / none
]

UNKNOWN_PAYER = "Unknown"


class DataFormatError(ValueError):
    """Raised when an uploaded file is not a recognizable Splitwise export."""


def read_csv(source: str | Path | IO | bytes) -> pd.DataFrame:
    """Read a CSV from a path, file object or raw bytes (UTF-8, BOM tolerated)."""
    if isinstance(source, bytes):
        source = io.BytesIO(source)
    try:
        df = pd.read_csv(source, encoding="utf-8-sig", skip_blank_lines=True, dtype=str,
                         keep_default_na=False)
    except Exception as exc:  # pragma: no cover - pandas error types vary
        raise DataFormatError(f"Could not parse CSV: {exc}") from exc
    df.columns = [c.strip() for c in df.columns]
    return df


def participant_columns(df: pd.DataFrame) -> list[str]:
    """Participants are the columns between 'Currency' and the added columns."""
    if "Currency" not in df.columns:
        raise DataFormatError("Missing 'Currency' column - not a Splitwise export.")
    after = list(df.columns[df.columns.get_loc("Currency") + 1:])
    return [c for c in after if c not in ADDED_COLUMNS and not c.startswith("Unnamed")]


def infer_payer(row: pd.Series, participants: list[str]) -> str:
    """The participant with the largest positive net paid the expense."""
    best, best_val = UNKNOWN_PAYER, 0.005
    for p in participants:
        v = row[p]
        if pd.notna(v) and v > best_val:
            best, best_val = p, v
    return best


def _summary_totals(summary: pd.DataFrame, participants: list[str]) -> dict[str, float] | None:
    """Per-participant values of the file's last summary row (the Splitwise footer), if any."""
    for _, row in summary.iloc[::-1].iterrows():
        values = pd.to_numeric(row[participants], errors="coerce")
        if values.notna().all():
            return {p: round(float(values[p]), 2) for p in participants}
    return None


def load_dataframe(source: str | Path | IO | bytes) -> pd.DataFrame:
    """Load and normalize a Splitwise / SplitwiseAnalytics CSV.

    * drops blank rows and summary rows (the 'Total balance' footer, or any row
      without a cost). Totals are always computed from the expense rows; a footer's
      values are kept only in ``df.attrs["file_totals"]`` for a cross-check.
    * parses dates and numbers
    * adds (or keeps, if already present) the SplitwiseAnalytics columns
    """
    df = read_csv(source)
    missing = [c for c in BASE_COLUMNS if c not in df.columns]
    if missing:
        raise DataFormatError(f"Missing required columns: {', '.join(missing)}")
    participants = participant_columns(df)
    if not participants:
        raise DataFormatError("No participant columns found after 'Currency'.")

    df = df[df["Description"].str.strip() != ""]
    is_summary = (df["Description"].str.strip().str.lower() == "total balance") | (df["Cost"].str.strip() == "")
    file_totals = _summary_totals(df[is_summary], participants)
    df = df[~is_summary].copy()

    df["Date"] = pd.to_datetime(df["Date"].str.strip(), errors="coerce")
    bad_dates = df["Date"].isna().sum()
    if bad_dates:
        raise DataFormatError(f"{bad_dates} row(s) have an invalid Date.")
    df["Description"] = df["Description"].str.strip()
    df["Category"] = df["Category"].str.strip()
    df["Currency"] = df["Currency"].str.strip()
    for col in ["Cost", *participants]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    # ---- added columns (keep values from a SplitwiseAnalytics export)
    def has(col: str) -> pd.Series:
        return df[col].astype(str).str.strip() != "" if col in df.columns else pd.Series(False, index=df.index)

    month = df["Date"].dt.strftime("%Y-%m")
    df["AffiliatedMonth"] = df["AffiliatedMonth"].where(has("AffiliatedMonth"), month) if "AffiliatedMonth" in df else month
    inferred = df.apply(infer_payer, axis=1, participants=participants)
    df["PaidBy"] = df["PaidBy"].where(has("PaidBy"), inferred) if "PaidBy" in df else inferred
    df["IsPayment"] = df["Category"].str.lower() == config.SPLITWISE_PAYMENT_CATEGORY.lower()
    for col in ["MainCategory", "SubCategory", "Item", "Confidence", "CategorySource"]:
        df[col] = df[col].fillna("").astype(str).str.strip() if col in df.columns else ""
    # A pre-filled category from an earlier export counts as a user decision.
    filled = (df["MainCategory"] != "") & (df["CategorySource"] == "")
    df.loc[filled, "CategorySource"] = "user"
    df.loc[filled & (df["Confidence"] == ""), "Confidence"] = "high"

    df = df.sort_values("Date", kind="stable").reset_index(drop=True)
    df.insert(0, "RowId", range(len(df)))
    df.attrs["participants"] = participants
    df.attrs["file_totals"] = file_totals
    out = df[["RowId", *BASE_COLUMNS, *participants, *ADDED_COLUMNS]]
    out.attrs.update(df.attrs)
    return out


def to_export_csv(df: pd.DataFrame) -> bytes:
    """Serialize for download: UTF-8 with BOM so Excel shows Hebrew correctly."""
    out = df.drop(columns=["RowId"], errors="ignore").copy()
    out["Date"] = pd.to_datetime(out["Date"]).dt.strftime("%Y-%m-%d")
    return out.to_csv(index=False).encode("utf-8-sig")
