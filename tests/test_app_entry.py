import importlib.util
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_app_module():
    spec = importlib.util.spec_from_file_location("app_entry", ROOT / "app.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_load_dotenv(tmp_path, monkeypatch):
    mod = load_app_module()
    monkeypatch.delenv("SA_TEST_A", raising=False)
    monkeypatch.delenv("SA_TEST_B", raising=False)
    monkeypatch.setenv("SA_TEST_KEEP", "original")
    env = tmp_path / ".env"
    env.write_text('# comment\nSA_TEST_A="quoted"\nexport SA_TEST_B=plain\nSA_TEST_KEEP=new\nSA_EMPTY=\nnot a pair\n',
                   encoding="utf-8")
    mod.load_dotenv(env)
    assert os.environ["SA_TEST_A"] == "quoted" and os.environ["SA_TEST_B"] == "plain"
    assert os.environ["SA_TEST_KEEP"] == "original"     # never overrides existing variables
    assert "SA_EMPTY" not in os.environ
    mod.load_dotenv(tmp_path / "missing.env")              # no error


def test_app_module_creates_flask_app():
    assert load_app_module().app.name == "splitwise_analytics.web"
