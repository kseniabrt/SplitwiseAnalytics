import json
from types import SimpleNamespace

import pytest

from splitwise_analytics import categorizer, config
from splitwise_analytics.categorizer import (AIError, Categorization, CategoryMemory, Taxonomy, apply_categories,
                                             categorize_by_rules, categorize_with_ai, normalize)
from splitwise_analytics.data_loader import load_dataframe

from .conftest import FakeAsk


def test_normalize():
    assert normalize("  Stop   Market ") == "stop market"


@pytest.mark.parametrize("desc,main,sub,item", [
    ("שופרסל דיל", "Groceries", "", "Shufersal"),
    ("סופרפארם", "Health", "Pharmacy", "Super-Pharm"),   # longest keyword beats "סופר"
    ("סופר", "Groceries", "", "Supermarket"),
    ("דלק מיצו", "Car", "Fuel", "Fuel"),
    ("Delek", "Car", "Fuel", "Fuel"),
    ("חשבון מים", "Home", "Bills", "Water"),
    ("שכירות אוקטובר", "Home", "Rent", "Rent"),
    ("alixprs", "Shopping", "Online", "AliExpress"),
    ("stop mrt", "Groceries", "", "Stop Market"),
])
def test_rules(desc, main, sub, item):
    c = categorize_by_rules(desc)
    assert (c.main, c.sub, c.item, c.confidence, c.source) == (main, sub, item, "high", "rules")


def test_short_keywords_need_word_boundary():
    # "ace" must not match inside "place"; "פז" must not match inside "פזורה"
    assert categorize_by_rules("place").source == "none"
    assert categorize_by_rules("פזורה").source == "none"
    assert categorize_by_rules("ace hardware").main == "Home"


def test_rules_generic_item_uses_description():
    c = categorize_by_rules("חלב")
    assert c.main == "Groceries" and c.item == "חלב"


def test_unknown_is_other_low_confidence():
    c = categorize_by_rules("qwerty")
    assert (c.main, c.confidence, c.source) == (config.UNCATEGORIZED, "low", "none")


def test_memory_persists_and_user_wins(tmp_path):
    path = tmp_path / "mem.json"
    mem = CategoryMemory(path)
    mem.put("Foo", Categorization("Home", "Other", "Foo", "high", "user"))
    mem.put("foo ", Categorization("Groceries", "", "Foo", "low", "ai"))  # must not override user
    reloaded = CategoryMemory(path)
    assert reloaded.get("FOO").main == "Home"
    assert json.loads(path.read_text(encoding="utf-8"))["foo"]["source"] == "user"


def test_memory_without_path_is_in_memory_only():
    mem = CategoryMemory(None)
    mem.put("x", Categorization("A", "", "x", "high", "ai"))
    assert mem.get("x").main == "A"


def test_taxonomy_defaults_and_custom(tmp_path):
    t = Taxonomy(tmp_path / "cats.json")
    assert "Groceries" in t.as_dict() and "Rent" in t.as_dict()["Home"]
    t.add("ילדים", "חוגים")
    t.add("Home", "Garden")
    t.add("Home", "Rent")  # existing - no-op
    again = Taxonomy(tmp_path / "cats.json")
    assert again.as_dict()["ילדים"] == ["חוגים"]
    assert "Garden" in again.as_dict()["Home"]
    assert "Home/Garden" in again.paths() and "Groceries" in again.paths()
    with pytest.raises(ValueError):
        t.add("  ")


def test_initial_required_groups_present():
    paths = Taxonomy(None).paths()
    for p in ["Groceries", "Home/Rent", "Home/Bills", "Home/Other", "Car/Maintenance", "Car/Fuel",
              "Restaurants", "Vacations", "Home/Streaming", "Home/Internet", "Home/Music"]:
        assert p in paths


def test_apply_categories_uses_memory_then_rules_and_keeps_user_rows(csv_bytes):
    df = load_dataframe(csv_bytes)
    mem = CategoryMemory(None)
    mem.put("zzqx unknown thing", Categorization("Leisure", "", "Zzqx", "high", "ai"))
    df.loc[0, ["MainCategory", "CategorySource"]] = ["Vacations", "user"]
    apply_categories(df, mem)
    assert df.loc[0, "MainCategory"] == "Vacations"          # user row untouched
    unk = df[df["Description"] == "zzqx unknown thing"].iloc[0]
    assert (unk["MainCategory"], unk["CategorySource"]) == ("Leisure", "ai")
    assert df[df["Description"] == "דלק"]["MainCategory"].iloc[0] == "Car"


def test_categorize_with_ai_batches_dedupes_and_caches(monkeypatch):
    monkeypatch.setattr(config, "AI_BATCH_SIZE", 2)
    ask = FakeAsk({"a": ("Home/Bills", "Electric", True)})
    mem = CategoryMemory(None)
    progress = []
    res = categorize_with_ai(["a", "b", "a", "c", " "], Taxonomy(None), mem, client=object(), ask=ask,
                             progress=lambda d, t: progress.append((d, t)))
    assert ask.calls == [["a", "b"], ["c"]]
    assert res["a"] == Categorization("Home", "Bills", "Electric", "high", "ai")
    assert res["b"].confidence == "low"
    assert mem.get("c").source == "ai"
    assert progress == [(2, 3), (3, 3)]


def test_categorize_with_ai_empty_input_makes_no_call():
    ask = FakeAsk()
    assert categorize_with_ai([], Taxonomy(None), CategoryMemory(None), client=object(), ask=ask) == {}
    assert ask.calls == []


def test_categorize_with_ai_propagates_errors():
    with pytest.raises(AIError):
        categorize_with_ai(["a"], Taxonomy(None), CategoryMemory(None), client=object(), ask=FakeAsk(fail=True))


# --------------------------------------------------------------- the real request builder
class FakeMessages:
    def __init__(self, response):
        self.response, self.kwargs = response, None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return self.response


def fake_client(text, stop_reason="end_turn"):
    resp = SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)])
    msgs = FakeMessages(resp)
    return SimpleNamespace(beta=SimpleNamespace(messages=msgs)), msgs


def test_ask_claude_sends_only_descriptions_and_parses():
    answer = json.dumps({"results": [{"id": 0, "path": "Groceries", "item": "Shufersal", "confident": True}]})
    client, msgs = fake_client(answer)
    out = categorizer._ask_claude(client, ["שופרסל"], Taxonomy(None).paths())
    assert out[0]["item"] == "Shufersal"
    sent = msgs.kwargs["messages"][0]["content"]
    assert "0: שופרסל" in sent
    for leak in ["100", "ILS", "YB", "KB", "2024"]:  # no amounts, currency, people, dates
        assert leak not in sent
    assert msgs.kwargs["model"] == config.AI_MODEL
    schema = msgs.kwargs["output_config"]["format"]["schema"]
    assert "Home/Rent" in schema["properties"]["results"]["items"]["properties"]["path"]["enum"]
    assert msgs.kwargs["fallbacks"] == "default"


@pytest.mark.parametrize("stop,msg", [("refusal", "declined"), ("max_tokens", "truncated")])
def test_ask_claude_stop_reasons(stop, msg):
    client, _ = fake_client("{}", stop_reason=stop)
    with pytest.raises(AIError, match=msg):
        categorizer._ask_claude(client, ["x"], ["Other"])


@pytest.mark.parametrize("desc,main,item", [
    ("ניצת", "Groceries", "Nitzat HaDuvdevan"),
    ("ניצת הגובדבן", "Groceries", "Nitzat HaDuvdevan"),
    ("קוק&בייק", "Home", "Cook & Bake"),
    ("cook and bake", "Home", "Cook & Bake"),
    ("שייק", "Restaurants", "Shake"),
    ("טרנזיט", "Restaurants", "Transit"),
])
def test_known_israeli_businesses(desc, main, item):
    c = categorize_by_rules(desc)
    assert (c.main, c.item, c.confidence) == (main, item, "high")


@pytest.mark.parametrize("desc,item", [
    ("חצי יינן", "Hatzi Hinam"), ("יצי חינם", "Hatzi Hinam"), ("1/2חינם", "Hatzi Hinam"),
    ("חצייינם", "Hatzi Hinam"), ("הום בנטר", "Home Center"), ("nitsat", "Nitzat HaDuvdevan"),
])
def test_fuzzy_typos_match_with_low_confidence(desc, item):
    c = categorize_by_rules(desc)
    assert (c.item, c.confidence, c.source) == (item, "low", "rules")


@pytest.mark.parametrize("desc", ["אגמון החולה", "חניות", "חלבון", "סופי", "ניצה"])
def test_fuzzy_does_not_overmatch(desc):
    assert categorize_by_rules(desc).source == "none"


def test_missing_credentials_gives_friendly_error():
    class NoAuthMessages:
        def create(self, **kwargs):
            raise TypeError('"Could not resolve authentication method. Expected one of api_key..."')
    client = SimpleNamespace(beta=SimpleNamespace(messages=NoAuthMessages()))
    with pytest.raises(AIError, match="No Claude API key"):
        categorizer._ask_claude(client, ["x"], ["Other"])


def test_other_type_errors_are_not_hidden():
    class Broken:
        def create(self, **kwargs):
            raise TypeError("unexpected keyword")
    with pytest.raises(TypeError):
        categorizer._ask_claude(SimpleNamespace(beta=SimpleNamespace(messages=Broken())), ["x"], ["Other"])


def test_credentials_detection(monkeypatch, tmp_path):
    for v in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE", "ANTHROPIC_CONFIG_DIR"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(categorizer.Path, "home", lambda: tmp_path / "home")
    assert categorizer.credentials_available() is False
    creds = tmp_path / "appdata" / "Anthropic" / "credentials"
    creds.mkdir(parents=True)
    (creds / "default.json").write_text("{}")
    assert categorizer.credentials_available() is True
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    assert categorizer.credentials_available() is True
