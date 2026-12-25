import io
import json
import time

from .conftest import FakeAsk


def rows_by_desc(client, desc):
    return [r for r in client.get("/api/data").get_json()["rows"] if r["Description"] == desc]


def wait_for_ai(client, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        s = client.get("/api/ai/status").get_json()
        if not s["running"]:
            return s
        time.sleep(0.05)
    raise AssertionError("AI job did not finish")


def test_index_page(client):
    r = client.get("/")
    assert r.status_code == 200 and b"SplitwiseAnalytics" in r.data


def test_data_endpoint(client):
    d = client.get("/api/data").get_json()
    assert d["participants"] == ["YB", "KB"]
    assert len(d["rows"]) == 8
    assert "Groceries" in d["taxonomy"]
    assert d["rows"][0]["Date"] == "2024-01-05"


def test_upload_valid_and_invalid(client, csv_bytes):
    r = client.post("/api/upload", data={"file": (io.BytesIO(csv_bytes), "export.csv")},
                    content_type="multipart/form-data")
    assert r.status_code == 200 and r.get_json()["rows"] == 8
    r = client.post("/api/upload", data={"file": (io.BytesIO(b"a,b\n1,2\n"), "bad.csv")},
                    content_type="multipart/form-data")
    assert r.status_code == 400 and "Missing required columns" in r.get_json()["error"]
    r = client.post("/api/upload", data={"file": (io.BytesIO(b"x"), "file.xlsx")},
                    content_type="multipart/form-data")
    assert r.status_code == 400
    assert client.post("/api/upload").status_code == 400


def test_load_sample(client):
    assert client.post("/api/load-sample").get_json()["rows"] == 8


def test_update_category_applies_to_same_description_and_is_remembered(client, state, tmp_path):
    rows = rows_by_desc(client, "שופרסל")
    assert len(rows) == 2
    r = client.post("/api/update", json={"row_id": rows[0]["RowId"], "field": "MainCategory", "value": "Home"})
    body = r.get_json()
    assert r.status_code == 200 and len(body["rows"]) == 2
    assert all(x["MainCategory"] == "Home" and x["CategorySource"] == "user" for x in body["rows"])
    assert body["rows"][0]["SubCategory"] == "Rent"   # sub-category kept valid for the new category
    mem = json.loads((tmp_path / "output" / "category_memory.json").read_text(encoding="utf-8"))
    assert mem["שופרסל"]["main"] == "Home" and mem["שופרסל"]["source"] == "user"
    # memory is applied to a newly loaded file
    client.post("/api/load-sample")
    assert all(x["MainCategory"] == "Home" for x in rows_by_desc(client, "שופרסל"))


def test_update_single_row_only(client):
    rows = rows_by_desc(client, "שופרסל")
    client.post("/api/update", json={"row_id": rows[0]["RowId"], "field": "Item", "value": "Shufersal Deal",
                                     "apply_to_same": False})
    items = [x["Item"] for x in rows_by_desc(client, "שופרסל")]
    assert sorted(items) == ["Shufersal", "Shufersal Deal"]


def test_new_category_via_edit_is_added_to_taxonomy(client):
    r = client.post("/api/update", json={"row_id": 0, "field": "MainCategory", "value": "ילדים"})
    assert "ילדים" in r.get_json()["taxonomy"]


def test_update_month_and_payer(client):
    assert client.post("/api/update", json={"row_id": 2, "field": "AffiliatedMonth", "value": "2024-02"}).status_code == 200
    assert client.post("/api/update", json={"row_id": 5, "field": "PaidBy", "value": "YB"}).status_code == 200
    rows = client.get("/api/data").get_json()["rows"]
    assert rows[2]["AffiliatedMonth"] == "2024-02" and rows[5]["PaidBy"] == "YB"


def test_update_validation(client):
    bad = [
        {"row_id": 0, "field": "Cost", "value": "1"},
        {"row_id": 0, "field": "AffiliatedMonth", "value": "2024-13"},
        {"row_id": 0, "field": "PaidBy", "value": "Bob"},
        {"row_id": 0, "field": "MainCategory", "value": "a/b"},
        {"row_id": 0, "field": "MainCategory", "value": ""},
        {"row_id": 999, "field": "Item", "value": "x"},
        {"field": "Item", "value": "x"},
    ]
    for body in bad:
        assert client.post("/api/update", json=body).status_code == 400, body


def test_confirm_marks_high_confidence(client):
    row = rows_by_desc(client, "zzqx unknown thing")[0]
    assert row["Confidence"] == "low"
    r = client.post("/api/confirm", json={"row_id": row["RowId"]}).get_json()
    assert r["rows"][0]["Confidence"] == "high" and r["rows"][0]["CategorySource"] == "user"
    assert client.post("/api/confirm", json={}).status_code == 400


def test_add_category(client, tmp_path):
    r = client.post("/api/categories", json={"main": "Pets", "sub": "Food"})
    assert r.status_code == 200 and "Food" in r.get_json()["taxonomy"]["Pets"]
    assert (tmp_path / "output" / "custom_categories.json").exists()
    assert client.post("/api/categories", json={"main": ""}).status_code == 400
    assert client.post("/api/categories", json={"main": "a/b"}).status_code == 400


def test_dashboard_endpoint_filters(client):
    d = client.get("/api/dashboard").get_json()
    assert d["summary"]["count"] == 7
    d = client.get("/api/dashboard?start=2024-02&end=2024-02&perspective=YB").get_json()
    assert d["summary"]["months"] == 1
    d = client.get("/api/dashboard?categories=Car").get_json()
    assert [c["category"] for c in d["categories"]] == ["Car"]


def test_edits_show_up_in_dashboard(client):
    before = {c["category"]: c["amount"] for c in client.get("/api/dashboard").get_json()["categories"]}
    client.post("/api/update", json={"row_id": 1, "field": "MainCategory", "value": "Vacations"})
    after = {c["category"]: c["amount"] for c in client.get("/api/dashboard").get_json()["categories"]}
    assert after["Vacations"] == before.get("Vacations", 0) + 200


def test_ai_preview_start_status(client, fake_ask):
    body = client.get("/api/ai/preview").get_json()
    provs = {p["id"]: p for p in body["providers"]}
    assert set(provs) == {"claude", "gemini"} and body["default_provider"] in provs
    assert "platform.claude.com" in provs["claude"]["key_url"]
    assert "aistudio.google.com" in provs["gemini"]["key_url"]
    assert all("memory only" in p["credentials_help"] for p in provs.values())
    preview = body["descriptions"]
    assert "zzqx unknown thing" in preview and len(preview) == len(set(preview))
    assert client.post("/api/ai/start").status_code == 200
    s = wait_for_ai(client)
    assert s["error"] is None and s["done"] == s["total"] == len(preview)
    row = rows_by_desc(client, "zzqx unknown thing")[0]
    assert (row["MainCategory"], row["Item"], row["CategorySource"]) == ("Leisure", "Zzqx", "ai")
    # answered items are cached and not sent again
    assert client.get("/api/ai/preview").get_json()["descriptions"] == []
    assert sum(len(c) for c in fake_ask.calls) == len(preview)


def test_ai_skips_user_decisions(client):
    client.post("/api/update", json={"row_id": 0, "field": "MainCategory", "value": "Groceries"})
    assert "שופרסל" not in client.get("/api/ai/preview").get_json()["descriptions"]


def test_ai_error_reported(client, state):
    state.ai_ask = FakeAsk(fail=True)
    client.post("/api/ai/start")
    s = wait_for_ai(client)
    assert s["error"] == "boom"


def test_ai_already_running(client, state):
    state.ai_job["running"] = True
    assert client.post("/api/ai/start").status_code == 409


def test_download_roundtrip(client, tmp_path):
    client.post("/api/update", json={"row_id": 2, "field": "AffiliatedMonth", "value": "2024-02"})
    r = client.get("/api/download")
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
    assert list((tmp_path / "output").glob("*_analytics_*.csv"))
    up = client.post("/api/upload", data={"file": (io.BytesIO(r.data), "back.csv")},
                     content_type="multipart/form-data")
    assert up.status_code == 200
    assert client.get("/api/data").get_json()["rows"][2]["AffiliatedMonth"] == "2024-02"


def test_ai_start_with_gemini_provider(client, fake_ask):
    assert client.post("/api/ai/start", json={"provider": "gemini"}).status_code == 200
    s = wait_for_ai(client)
    assert s["error"] is None and s["provider"].startswith("Gemini")
    assert rows_by_desc(client, "zzqx unknown thing")[0]["CategorySource"] == "ai"


def test_ai_start_unknown_provider(client):
    assert client.post("/api/ai/start", json={"provider": "nope"}).status_code == 400


def test_ai_sends_only_low_confidence_by_default(client, fake_ask):
    body = client.get("/api/ai/preview").get_json()
    low = body["descriptions"]
    assert "zzqx unknown thing" in low                       # unknown -> low confidence
    assert "שופרסל" not in low and "דלק" not in low          # rules matched confidently
    every = client.get("/api/ai/preview?include_confident=1").get_json()["descriptions"]
    assert {"שופרסל", "דלק"} <= set(every) and set(low) <= set(every)
    assert body["confident_count"] == len(every) - len(low) > 0

    client.post("/api/ai/start", json={"provider": "gemini"})
    wait_for_ai(client)
    sent = [d for call in fake_ask.calls for d in call]
    assert sorted(sent) == sorted(low)


def test_ai_include_confident_sends_rule_matches_too(client, fake_ask):
    every = client.get("/api/ai/preview?include_confident=1").get_json()["descriptions"]
    client.post("/api/ai/start", json={"provider": "gemini", "include_confident": True})
    wait_for_ai(client)
    assert sorted(d for call in fake_ask.calls for d in call) == sorted(every)


def test_dashboard_reports_totals_check(client, csv_bytes):
    assert client.get("/api/dashboard").get_json()["totals_check"]["status"] == "match"
    wrong = csv_bytes.replace(b"1950.00,-1950.00", b"10.00,-10.00")
    client.post("/api/upload", data={"file": (io.BytesIO(wrong), "w.csv")}, content_type="multipart/form-data")
    d = client.get("/api/dashboard").get_json()
    assert d["totals_check"]["status"] == "mismatch"
    assert d["balances"]["final"] == {"YB": 1950.0, "KB": -1950.0}   # computed, not the file's row


def test_taxonomy_order_is_preserved(client):
    """Chart colors follow category order, so the API must not sort categories alphabetically."""
    from splitwise_analytics import config
    names = list(client.get("/api/data").get_json()["taxonomy"])
    assert names[:len(config.DEFAULT_CATEGORIES)] == list(config.DEFAULT_CATEGORIES)
    client.post("/api/categories", json={"main": "Aardvark"})
    assert list(client.get("/api/data").get_json()["taxonomy"])[-1] == "Aardvark"   # new ones go last
