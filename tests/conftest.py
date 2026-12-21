import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from splitwise_analytics.web import create_app  # noqa: E402

# A small Splitwise export: blank lines, a full-amount row, a 0/0 row,
# a settle-up payment and the trailing "Total balance" row.
SPLITWISE_CSV = """Date,Description,Category,Cost,Currency,YB,KB

2024-01-05,שופרסל,General,100.00,ILS,50.00,-50.00
2024-01-20,דלק,General,200.00,ILS,-100.00,100.00
2024-01-31,שכירות פברואר,General,4000.00,ILS,2000.00,-2000.00
2024-02-03,סופרפארם,General,60.00,ILS,-60.00,60.00
2024-02-10,zzqx unknown thing,General,30.00,ILS,15.00,-15.00
2024-02-11,rent alone,General,500.00,ILS,0.00,0.00
2024-02-12,YB paid KB,Payment,85.00,ILS,85.00,-85.00
2024-03-01,שופרסל,General,80.00,ILS,-40.00,40.00

2024-03-02,Total balance, , ,ILS,1950.00,-1950.00
"""


@pytest.fixture
def csv_bytes():
    return SPLITWISE_CSV.encode("utf-8")


class FakeAsk:
    """Stands in for the Claude call: records what was sent, answers deterministically."""

    def __init__(self, answers=None, fail=False):
        self.answers = answers or {}
        self.calls = []
        self.fail = fail

    def __call__(self, client, descriptions, paths):
        self.calls.append(list(descriptions))
        if self.fail:
            from splitwise_analytics.categorizer import AIError
            raise AIError("boom")
        out = {}
        for i, d in enumerate(descriptions):
            path, item, confident = self.answers.get(d, ("Other", d, False))
            out[i] = {"id": i, "path": path, "item": item, "confident": confident}
        return out


@pytest.fixture
def fake_ask():
    return FakeAsk({"zzqx unknown thing": ("Leisure", "Zzqx", True)})


@pytest.fixture
def app(tmp_path, csv_bytes, fake_ask):
    sample = tmp_path / "sample.csv"
    sample.write_bytes(csv_bytes)
    application = create_app(output_dir=tmp_path / "output", sample_file=sample,
                              ai_client_factory=lambda api_key=None: object(), ai_ask=fake_ask)
    application.config["TESTING"] = True
    return application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def state(app):
    return app.extensions["state"]
