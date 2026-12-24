import pytest

from splitwise_analytics import analytics
from splitwise_analytics.categorizer import apply_categories
from splitwise_analytics.data_loader import load_dataframe


@pytest.fixture
def df(csv_bytes):
    return apply_categories(load_dataframe(csv_bytes), None)


P = ["YB", "KB"]


def test_owed_shares_even_split_full_amount_and_unknown(df):
    shares = analytics.owed_shares(df, P)
    first = shares.loc[0]                         # 100 split 50/50
    assert (first["YB"], first["KB"]) == (50, 50)
    pharm = shares.loc[df["Description"] == "סופרפארם"].iloc[0]  # KB paid 60 fully for YB
    assert (pharm["YB"], pharm["KB"]) == (60, 0)
    alone = shares.loc[df["Description"] == "rent alone"].iloc[0]  # 0/0 unknown -> even split
    assert (alone["YB"], alone["KB"]) == (250, 250)
    # shares always add up to the cost
    assert (shares.sum(axis=1) - df["Cost"]).abs().max() < 0.01


def test_owed_shares_follow_user_payer(df):
    df.loc[df["Description"] == "rent alone", "PaidBy"] = "YB"
    alone = analytics.owed_shares(df, P).loc[df["Description"] == "rent alone"].iloc[0]
    assert (alone["YB"], alone["KB"]) == (500, 0)


def test_payments_excluded_from_spending(df):
    exp = analytics.with_amount(df, P)
    assert not exp["IsPayment"].any()
    assert exp["Amount"].sum() == pytest.approx(100 + 200 + 4000 + 60 + 30 + 500 + 80)


def test_perspective_share(df):
    total_kb = analytics.with_amount(df, P, "KB")["Amount"].sum()
    total_yb = analytics.with_amount(df, P, "YB")["Amount"].sum()
    assert total_kb + total_yb == pytest.approx(analytics.with_amount(df, P)["Amount"].sum())
    # unknown perspective falls back to total
    assert analytics.with_amount(df, P, "nobody")["Amount"].sum() == pytest.approx(4970)


def test_filter_by_affiliated_month_and_category(df):
    df.loc[2, "AffiliatedMonth"] = "2024-02"  # rent paid in Jan, belongs to Feb
    feb = analytics.filter_df(df, "2024-02", "2024-02")
    assert "שכירות פברואר" in feb["Description"].tolist()
    assert analytics.filter_df(df, "2024-03-15", None)["AffiliatedMonth"].min() == "2024-03"
    only = analytics.filter_df(df, categories=["Car"])
    assert set(only["MainCategory"]) == {"Car"}


def test_monthly_by_category_fills_gaps(df):
    df.loc[df.index[-1], "AffiliatedMonth"] = "2024-05"
    m = analytics.monthly_by_category(analytics.with_amount(df, P))
    assert m["months"] == ["2024-01", "2024-02", "2024-03", "2024-04", "2024-05"]
    totals = [sum(s["values"][i] for s in m["series"]) for i in range(5)]
    assert totals[3] == 0 and totals[0] == pytest.approx(4300)
    # series sorted by size: Home (rent) first
    assert m["series"][0]["name"] == "Home"


def test_category_totals_and_shares(df):
    cats = analytics.category_totals(analytics.with_amount(df, P))
    assert cats[0]["category"] == "Home"
    assert sum(c["share"] for c in cats) == pytest.approx(1, abs=1e-3)


def test_hierarchy_and_top_items(df):
    exp = analytics.with_amount(df, P)
    h = analytics.hierarchy(exp)
    assert {"main": "Groceries", "sub": "", "item": "Shufersal", "amount": 180.0} in h
    top = analytics.top_items(exp, n=2)
    assert len(top) == 2 and top[0]["amount"] >= top[1]["amount"]


def test_monthly_by_payer(df):
    p = analytics.monthly_by_payer(analytics.with_amount(df, P))
    names = {s["name"] for s in p["series"]}
    assert {"YB", "KB"} <= names


def test_balances_match_splitwise_total(df):
    b = analytics.balances(df, P)
    assert b["final"] == {"YB": 1950.0, "KB": -1950.0}   # matches the 'Total balance' row
    assert b["series"][0]["values"][-1] == 1950.0
    assert b["dates"] == sorted(b["dates"])


def test_month_range_empty():
    import pandas as pd
    assert analytics.month_range(pd.Series([], dtype=str)) == []


def test_dashboard_shape_and_empty_filter(df):
    d = analytics.dashboard(df, P)
    assert set(d) >= {"summary", "monthly", "categories", "hierarchy", "top_items", "payers", "balances"}
    assert d["summary"]["count"] == 7 and d["currencies"] == ["ILS"]
    empty = analytics.dashboard(df, P, start="2030-01")
    assert empty["summary"] == {"total": 0, "count": 0, "months": 0, "monthly_avg": 0, "low_confidence": 0}
    assert empty["monthly"]["months"] == []


def test_totals_check_statuses(df):
    computed = {"YB": 1950.0, "KB": -1950.0}
    ok = analytics.totals_check(df, P, {"YB": 1950.0, "KB": -1950.0})
    assert ok["status"] == "match" and ok["computed"] == computed
    bad = analytics.totals_check(df, P, {"YB": 2000.0, "KB": -2000.0})
    assert bad["status"] == "mismatch" and bad["difference"] == {"YB": -50.0, "KB": 50.0}
    none = analytics.totals_check(df, P, None)
    assert none["status"] == "no_file_total" and none["computed"] == computed


def test_wrong_footer_does_not_change_computed_totals(csv_bytes):
    from splitwise_analytics.data_loader import load_dataframe
    wrong = csv_bytes.replace(b"1950.00,-1950.00", b"9999.00,-9999.00")
    d = load_dataframe(wrong)
    out = analytics.dashboard(d, P, file_totals=d.attrs["file_totals"])
    assert out["balances"]["final"] == {"YB": 1950.0, "KB": -1950.0}
    assert out["totals_check"]["status"] == "mismatch"
