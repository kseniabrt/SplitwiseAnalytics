import sys
from pathlib import Path

from splitwise_analytics import analytics, config
from splitwise_analytics.data_loader import load_dataframe, read_csv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from make_sample_data import make_sample  # noqa: E402


def test_bundled_sample_loads_with_round_amounts():
    df = load_dataframe(config.SAMPLE_DATA_FILE)
    assert len(df) > 50
    assert set(df["Cost"]) == {100.0}
    assert (df[df.attrs["participants"]].sum(axis=1).abs() < 0.01).all()


def test_bundled_sample_footer_matches_balances():
    raw = read_csv(config.SAMPLE_DATA_FILE)
    footer = raw[raw["Description"] == "Total balance"].iloc[0]
    df = load_dataframe(config.SAMPLE_DATA_FILE)
    final = analytics.balances(df, df.attrs["participants"])["final"]
    for p, v in final.items():
        assert float(footer[p]) == v


def test_make_sample(tmp_path, csv_bytes):
    src = tmp_path / "src.csv"
    src.write_bytes(csv_bytes)
    n = make_sample(src, tmp_path / "out.csv", every=2, amount=10)
    df = load_dataframe(tmp_path / "out.csv")
    assert n == len(df) == 4
    assert set(df["Cost"]) == {10.0}
    assert df.loc[0, "YB"] == 5 and df.loc[0, "KB"] == -5
