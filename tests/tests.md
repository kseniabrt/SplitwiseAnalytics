# Tests

## How to run

```bash
pip install -r requirements.txt
python -m pytest                                  # all tests
python -m pytest -q --cov=splitwise_analytics --cov-report=term-missing   # with coverage
python -m pytest tests/test_web.py -k ai          # a subset
```

The tests make no network calls. The Claude and Gemini APIs are replaced by fakes (`FakeAsk` in
`conftest.py`, fake clients in `test_categorizer.py` / `test_gemini.py`), and every test writes to a temporary `output/` folder.

## Coverage (latest run: 124 tests, 99% line coverage)

| Module | Coverage | Not covered |
|---|---|---|
| `analytics.py` | 100% | |
| `data_loader.py` | 100% | |
| `web.py` | 100% | |
| `config.py` | 100% | |
| `categorizer.py` | 98% | the live Claude call's network error handlers and the Claude SDK client factory (need real credentials) |

## What is tested

| File | Area | Tests |
|---|---|---|
| `test_data_loader.py` | Parsing Splitwise exports | blank lines and summary rows dropped (`Total balance` text or no cost, any language); footer values kept only for the cross-check; no footer; types parsed; BOM tolerated; added columns and defaults; payer inference (even, full-amount, 0/0 → Unknown, 3 participants); `Payment` rows flagged; missing columns, no participants and bad dates rejected; export → re-import keeps user edits; export is UTF-8 with BOM |
| `test_categorizer.py` | Categorization | keyword rules (Hebrew/English, known Israeli businesses, longest match wins, whole-word short keywords); fuzzy typo matching (low confidence) and false-positive guards; unknown → `Other`/low; memory persistence, where user decisions are never overwritten by AI; taxonomy defaults (all initial required groups) and custom categories; memory → rules order; AI batching, dedup, caching, progress, errors; **privacy**: the request contains only descriptions (no amounts, currency, people, dates); structured output schema and refusal/truncation handling; missing-credentials message and credential detection |
| `test_gemini.py` | Gemini provider | request contains only descriptions; system prompt + JSON schema config; 429 retry with backoff then success; rate limit exhausted; bad key / server errors; empty answer; key detection; provider list, privacy note, default-provider choice |
| `test_session_keys.py` | Session API keys | set/get/forget; expiry after idle time (use extends it, checking doesn't); key validation; key passed to the AI client; key never echoed in responses and never found in any file on disk (incl. download); forget-after-run; error messages scrubbed of the key; forget all |
| `test_analytics.py` | Charts' numbers | participant shares (even, full, unknown, user-set payer) sum to cost; payments excluded; perspectives; month/category filters using affiliated month; monthly gaps filled; category totals/shares; hierarchy; top items; payer series; balances computed from rows; totals check (match / mismatch / no footer); a wrong footer doesn't change the computed totals; empty filters |
| `test_web.py` | Flask API | page and data endpoints; upload (valid, invalid, non-CSV, missing); sample reload; edits (same-description propagation, single-row, sub-category kept valid, new category added, month/payer, validation errors); confirm; add category; dashboard filters; totals check reported (and a wrong footer ignored); edits reflected in charts; AI preview (both providers)/start/status, only low-confidence items sent by default, opt-in to also send confident rule matches, start with Gemini, unknown provider rejected, cached answers not resent, user items skipped, error reporting, concurrent start; download saved to `output/` and re-uploaded; category order kept in the API (it decides chart colors) |
| `test_app_entry.py` | Entry point | `.env` loading (quotes, `export`, comments, never overrides existing variables); `app.py` builds the Flask app |
| `test_sample_data.py` | Sample data | bundled sample loads, all costs 100, rows balanced; totals identical with the footer removed; generator script |
