import pandas as pd
import pytest

from splitwise_analytics.data_loader import (ADDED_COLUMNS, UNKNOWN_PAYER, DataFormatError, infer_payer,
                                             load_dataframe, participant_columns, read_csv, to_export_csv)


def test_loads_splitwise_export_and_drops_total_row(csv_bytes):
    df = load_dataframe(csv_bytes)
    assert len(df) == 8
    assert "Total balance" not in df["Description"].tolist()
    assert df.attrs["participants"] == ["YB", "KB"]
    assert list(df["RowId"]) == list(range(8))


def test_parses_types(csv_bytes):
    df = load_dataframe(csv_bytes)
    assert pd.api.types.is_datetime64_any_dtype(df["Date"])
    assert df["Cost"].dtype == float and df["YB"].dtype == float


def test_added_columns_present_with_defaults(csv_bytes):
    df = load_dataframe(csv_bytes)
    for col in ADDED_COLUMNS:
        assert col in df.columns
    assert df.loc[0, "AffiliatedMonth"] == "2024-01"
    assert df.loc[0, "CategorySource"] == ""


@pytest.mark.parametrize("desc,payer", [("שופרסל", "YB"), ("דלק", "KB"), ("סופרפארם", "KB"),
                                        ("rent alone", UNKNOWN_PAYER)])
def test_payer_inference(csv_bytes, desc, payer):
    df = load_dataframe(csv_bytes)
    assert df[df["Description"] == desc]["PaidBy"].iloc[0] == payer


def test_infer_payer_picks_largest_positive_with_three_participants():
    row = pd.Series({"A": 10.0, "B": 30.0, "C": -40.0})
    assert infer_payer(row, ["A", "B", "C"]) == "B"


def test_payment_rows_flagged(csv_bytes):
    df = load_dataframe(csv_bytes)
    assert df["IsPayment"].sum() == 1
    assert df[df["IsPayment"]]["Description"].iloc[0] == "YB paid KB"


def test_three_participants():
    csv = "Date,Description,Category,Cost,Currency,A,B,C\n2024-01-01,x,General,90,ILS,60,-30,-30\n"
    df = load_dataframe(csv.encode())
    assert df.attrs["participants"] == ["A", "B", "C"]
    assert df.loc[0, "PaidBy"] == "A"


def test_bom_is_tolerated(csv_bytes):
    df = load_dataframe(b"\xef\xbb\xbf" + csv_bytes)
    assert "Date" in df.columns and len(df) == 8


def test_missing_columns_rejected():
    with pytest.raises(DataFormatError, match="Missing required columns"):
        load_dataframe(b"Date,Description\n2024-01-01,x\n")


def test_no_participants_rejected():
    with pytest.raises(DataFormatError, match="participant"):
        load_dataframe(b"Date,Description,Category,Cost,Currency\n2024-01-01,x,General,1,ILS\n")


def test_bad_date_rejected():
    with pytest.raises(DataFormatError, match="invalid Date"):
        load_dataframe(b"Date,Description,Category,Cost,Currency,A,B\nnot-a-date,x,General,10,ILS,5,-5\n")


def test_participant_columns_requires_currency():
    with pytest.raises(DataFormatError):
        participant_columns(pd.DataFrame(columns=["Date", "A"]))


def test_export_roundtrip_keeps_user_fields(csv_bytes):
    df = load_dataframe(csv_bytes)
    df.loc[0, ["MainCategory", "SubCategory", "Item", "Confidence", "CategorySource"]] = \
        ["Groceries", "", "Shufersal", "high", "user"]
    df.loc[1, "AffiliatedMonth"] = "2023-12"
    df.loc[5, "PaidBy"] = "YB"
    df.loc[2, "MainCategory"] = "Home"  # category without source -> treated as user decision
    again = load_dataframe(to_export_csv(df))
    assert again.loc[0, "Item"] == "Shufersal" and again.loc[0, "CategorySource"] == "user"
    assert again.loc[1, "AffiliatedMonth"] == "2023-12"
    assert again.loc[5, "PaidBy"] == "YB"
    assert again.loc[2, "CategorySource"] == "user" and again.loc[2, "Confidence"] == "high"
    assert again.attrs["participants"] == ["YB", "KB"]


def test_export_is_utf8_with_bom_and_no_rowid(csv_bytes):
    data = to_export_csv(load_dataframe(csv_bytes))
    assert data.startswith(b"\xef\xbb\xbf")
    text = data.decode("utf-8-sig")
    assert "RowId" not in text.splitlines()[0]
    assert "שופרסל" in text


def test_read_csv_accepts_path(tmp_path, csv_bytes):
    p = tmp_path / "x.csv"
    p.write_bytes(csv_bytes)
    assert "Description" in read_csv(p).columns


def test_footer_values_kept_only_for_checking(csv_bytes):
    df = load_dataframe(csv_bytes)
    assert df.attrs["file_totals"] == {"YB": 1950.0, "KB": -1950.0}
    assert len(df) == 8                                   # footer is not an expense row


def test_no_footer():
    csv = "Date,Description,Category,Cost,Currency,A,B\n2024-01-01,x,General,10,ILS,5,-5\n"
    assert load_dataframe(csv.encode()).attrs["file_totals"] is None


def test_footer_detected_by_missing_cost_whatever_its_text():
    csv = ("Date,Description,Category,Cost,Currency,A,B\n2024-01-01,x,General,10,ILS,5,-5\n\n"
           "2024-01-02,יתרה כוללת, , ,ILS,7.00,-7.00\n")
    df = load_dataframe(csv.encode())
    assert len(df) == 1 and df.attrs["file_totals"] == {"A": 7.0, "B": -7.0}


def test_footer_attrs_survive_export_roundtrip(csv_bytes):
    again = load_dataframe(to_export_csv(load_dataframe(csv_bytes)))
    assert again.attrs["file_totals"] is None           # our export has no footer; totals are computed
