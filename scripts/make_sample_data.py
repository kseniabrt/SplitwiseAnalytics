"""Create sample_data/sample_export.csv from a real Splitwise export.

Keeps every Nth expense, replaces each cost by a fixed round amount (100) and
rescales participant nets proportionally (so who-paid and split type are kept),
then appends a recomputed 'Total balance' row in Splitwise format.

Usage:  python scripts/make_sample_data.py data/<export>.csv [--every 7] [--amount 100]
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from splitwise_analytics.config import SAMPLE_DATA_FILE  # noqa: E402
from splitwise_analytics.data_loader import participant_columns, read_csv  # noqa: E402


def make_sample(src: Path, dst: Path, every: int = 7, amount: float = 100.0) -> int:
    df = read_csv(src)
    participants = participant_columns(df)
    df = df[(df["Description"].str.strip() != "") & (df["Cost"].str.strip() != "")]
    df = df[df["Description"].str.strip().str.lower() != "total balance"].iloc[::every]

    rows, totals = [], {p: 0.0 for p in participants}
    for _, r in df.iterrows():
        cost = float(r["Cost"]) or 1.0
        nets = {p: round(float(r[p] or 0) / cost * amount) for p in participants}
        # keep nets summing to zero after rounding
        drift = sum(nets.values())
        if drift:
            biggest = max(nets, key=lambda p: abs(nets[p]))
            nets[biggest] -= drift
        for p in participants:
            totals[p] += nets[p]
        rows.append([r["Date"], r["Description"], r["Category"], f"{amount:.2f}", r["Currency"],
                     *[f"{nets[p]:.2f}" for p in participants]])

    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["Date", "Description", "Category", "Cost", "Currency", *participants])
        w.writerow([])
        w.writerows(rows)
        w.writerow([])
        w.writerow([rows[-1][0], "Total balance", " ", " ", rows[-1][4],
                    *[f"{totals[p]:.2f}" for p in participants]])
    return len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source", type=Path)
    ap.add_argument("--out", type=Path, default=SAMPLE_DATA_FILE)
    ap.add_argument("--every", type=int, default=7)
    ap.add_argument("--amount", type=float, default=100.0)
    a = ap.parse_args()
    n = make_sample(a.source, a.out, a.every, a.amount)
    print(f"Wrote {n} rows to {a.out}")
