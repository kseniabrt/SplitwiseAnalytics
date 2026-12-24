"""Aggregations behind the dashboard plots (pure pandas, JSON-friendly output)."""
from __future__ import annotations

import pandas as pd

from .data_loader import UNKNOWN_PAYER

TOTAL = "total"  # perspective: full shared cost


def owed_shares(df: pd.DataFrame, participants: list[str]) -> pd.DataFrame:
    """Each participant's share of each expense (what they consumed).

    Splitwise stores net = paid - owed per participant. Assuming the PaidBy
    person paid the whole cost: owed = -net for everyone else, and
    owed = cost - net for the payer. Works for any number of participants.
    """
    shares = pd.DataFrame(index=df.index)
    for p in participants:
        is_payer = df["PaidBy"] == p
        shares[p] = (-df[p]).where(~is_payer, df["Cost"] - df[p])
    # Unknown payer with all nets 0: nobody can be attributed -> split evenly.
    unknown = df["PaidBy"] == UNKNOWN_PAYER
    if unknown.any():
        even = df.loc[unknown, "Cost"] / len(participants)
        for p in participants:
            shares.loc[unknown, p] = shares.loc[unknown, p].where(shares.loc[unknown, p].abs() > 0.005, even)
    return shares.clip(lower=0)


def filter_df(df: pd.DataFrame, start: str | None = None, end: str | None = None,
              categories: list[str] | None = None) -> pd.DataFrame:
    """Filter by affiliated month range (YYYY-MM, inclusive) and main categories."""
    out = df
    if start:
        out = out[out["AffiliatedMonth"] >= start[:7]]
    if end:
        out = out[out["AffiliatedMonth"] <= end[:7]]
    if categories:
        out = out[out["MainCategory"].isin(categories)]
    return out


def with_amount(df: pd.DataFrame, participants: list[str], perspective: str = TOTAL) -> pd.DataFrame:
    """Expenses only (no settle-up payments), with an 'Amount' column for the perspective."""
    exp = df[~df["IsPayment"]].copy()
    if perspective == TOTAL or perspective not in participants:
        exp["Amount"] = exp["Cost"]
    else:
        exp["Amount"] = owed_shares(exp, participants)[perspective]
    return exp


def month_range(months: pd.Series) -> list[str]:
    if months.empty:
        return []
    idx = pd.period_range(months.min(), months.max(), freq="M")
    return [str(p) for p in idx]


def monthly_by_category(exp: pd.DataFrame) -> dict:
    months = month_range(exp["AffiliatedMonth"])
    pivot = (exp.pivot_table(index="AffiliatedMonth", columns="MainCategory", values="Amount",
                             aggfunc="sum", fill_value=0).reindex(months, fill_value=0))
    order = pivot.sum().sort_values(ascending=False).index
    return {"months": months,
            "series": [{"name": c, "values": [round(v, 2) for v in pivot[c]]} for c in order]}


def category_totals(exp: pd.DataFrame) -> list[dict]:
    g = exp.groupby("MainCategory")["Amount"].agg(["sum", "count"]).sort_values("sum", ascending=False)
    total = g["sum"].sum() or 1
    return [{"category": c, "amount": round(r["sum"], 2), "count": int(r["count"]),
             "share": round(r["sum"] / total, 4)} for c, r in g.iterrows()]


def hierarchy(exp: pd.DataFrame) -> list[dict]:
    """Category -> Sub-category -> Item tree for a sunburst."""
    g = exp.groupby(["MainCategory", "SubCategory", "Item"])["Amount"].sum().reset_index()
    return [{"main": r.MainCategory, "sub": r.SubCategory, "item": r.Item, "amount": round(r.Amount, 2)}
            for r in g.itertuples() if r.Amount > 0]


def top_items(exp: pd.DataFrame, n: int = 15) -> list[dict]:
    g = (exp.groupby(["Item", "MainCategory"])["Amount"].agg(["sum", "count"])
         .sort_values("sum", ascending=False).head(n))
    return [{"item": i, "category": c, "amount": round(r["sum"], 2), "count": int(r["count"])}
            for (i, c), r in g.iterrows()]


def monthly_by_payer(exp: pd.DataFrame) -> dict:
    months = month_range(exp["AffiliatedMonth"])
    pivot = (exp.pivot_table(index="AffiliatedMonth", columns="PaidBy", values="Cost",
                             aggfunc="sum", fill_value=0).reindex(months, fill_value=0))
    return {"months": months,
            "series": [{"name": c, "values": [round(v, 2) for v in pivot[c]]} for c in pivot.columns]}


def balances(df: pd.DataFrame, participants: list[str]) -> dict:
    """Running net balance per participant (positive = is owed money), by date.

    Uses the full dataset (balances are cumulative, not range-filtered).
    """
    daily = df.groupby(df["Date"].dt.strftime("%Y-%m-%d"))[participants].sum().cumsum()
    final = df[participants].sum()
    return {"dates": list(daily.index),
            "series": [{"name": p, "values": [round(v, 2) for v in daily[p]]} for p in participants],
            "final": {p: round(final[p], 2) for p in participants}}


def totals_check(df: pd.DataFrame, participants: list[str], file_totals: dict | None) -> dict:
    """Compare the balances computed from the rows with the file's own total row (if any).

    The app always uses the computed values; the file's row is only informational.
    """
    computed = {p: round(float(df[p].sum()), 2) for p in participants}
    if not file_totals:
        return {"status": "no_file_total", "computed": computed, "file": None, "difference": None}
    diff = {p: round(computed[p] - float(file_totals.get(p, 0)), 2) for p in participants}
    status = "match" if all(abs(v) < 0.01 for v in diff.values()) else "mismatch"
    return {"status": status, "computed": computed, "file": file_totals, "difference": diff}


def summary(exp: pd.DataFrame) -> dict:
    months = exp["AffiliatedMonth"].nunique()
    total = exp["Amount"].sum()
    return {"total": round(total, 2), "count": int(len(exp)),
            "months": int(months), "monthly_avg": round(total / months, 2) if months else 0,
            "low_confidence": int((exp["Confidence"] == "low").sum())}


def dashboard(df: pd.DataFrame, participants: list[str], start: str | None = None, end: str | None = None,
              categories: list[str] | None = None, perspective: str = TOTAL,
              file_totals: dict | None = None) -> dict:
    exp = with_amount(filter_df(df, start, end, categories), participants, perspective)
    return {
        "summary": summary(exp),
        "monthly": monthly_by_category(exp),
        "categories": category_totals(exp),
        "hierarchy": hierarchy(exp),
        "top_items": top_items(exp),
        "payers": monthly_by_payer(exp),
        "balances": balances(df, participants),
        "totals_check": totals_check(df, participants, file_totals),
        "currencies": sorted(df["Currency"].unique().tolist()),
    }
