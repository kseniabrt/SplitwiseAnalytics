# SplitwiseAnalytics app prompts log to AI Agent for building and refining the app

## prompt_0001_2026.12.21.17.23.00
Hi Claude, how are you? We have a new exciting project to create an app: SplitwiseAnalytics. 
Please read all specifications (context.md, requirements.md), plan, drill me for more information and clarifications as needed, and then implement. 

## claude_0001_2026.12.21.17.55.00
Read context.md and requirements.md and profiled the export (1,068 rows, 2024-06 to 2026-12, ILS only, participants YB/KB; the row sums reconcile with the 'Total balance' row). Asked 4 clarifying questions; all answered with the recommended option: Claude API for AI; batch unique names only; affiliated date = month (YYYY-MM); remember corrections across sessions.
Implemented v0.1:
- Flask app (`python app.py`), Bootstrap dark UI, Plotly charts, Tabulator editable tables (Dashboard / Review categories / Transactions / Categories tabs), upload, sample data, download (also saved to output/).
- Added fields: AffiliatedMonth, PaidBy, IsPayment, MainCategory, SubCategory, Item, Confidence, CategorySource.
- Categorization: user memory -> cached AI -> keyword rules (Hebrew/English) -> Claude (claude-opus-5-5, structured output, names-only batches, preview and confirm before sending). Low-confidence items highlighted; edits apply to same-description rows and are remembered.
- Charts: monthly stacked by category, category bars, sunburst, top items, who-paid by month, balance over time, KPI tiles, a table view for each chart; filters for month range, categories, and total vs. participant share.
- sample_data/sample_export.csv (every 7th row, cost 100) + scripts/make_sample_data.py; .gitignore extended (output/, caches, coverage, venv, .env); requirements.txt; README; tests/ (75 tests, 97% coverage) + tests/tests.md; requirements.md updated (data preparation, plots, decisions log).
Open items for user: approve the suggested extra categories; AI not yet run live (no API credentials on this machine).

## prompt_0002_2026.12.21.18.10.00
I see that there are famous and known businesses in israel that should have been classified easily, like ניצת that is ניצת הדובדבן a groceries category, or קוק&בייק that it is the cook&bake shop, or חצי יינן that is חצי חינם with a spelling mistake that should have been classified, or שייק that supposed to be interpreted as Shake that is restaurants, or טרנזיט that is a restaurant bussiness. Can we use google gemini api? maybe it knows the local bussinesses better?

## claude_0002_2026.12.21.18.25.00
Explained that these items were unclassified because no AI had run yet (no API credentials on this machine); only the offline keyword rules ran.
Changes:
- Added the named businesses and other known Israeli chains/restaurants (Nitzat HaDuvdevan, Cook & Bake, Shake, Transit, Keshet Teamim, Roladin, Benedict, Bruno, Greco, Giraffe) to the keyword rules.
- Added fuzzy typo matching (חצי יינן / יצי חינם / 1/2חינם -> Hatzi Hinam, הום בנטר -> Home Center, nitsat -> Nitzat). Matches are marked low confidence so they show up for review; tuned to avoid false hits (e.g. אגמון החולה is not matched to Amazon).
- Rewrote the Claude prompt for Israeli businesses, shortened names, look-alike/sound-alike letter typos and transliterations.
- On real data, offline coverage went from 618 to 692 of 1,068 rows. 92 tests pass (98% coverage).
Gemini: possible (pluggable provider), but recommended trying Claude with the improved prompt first and comparing on the same items; web-search grounding (Claude web search or Gemini Google Search) is the stronger lever for small local businesses. Asked the user which way to go.

## prompt_0003_2026.12.21.18.40.00
i got an error when clicking on "AI categorize": AI categorization stopped: "Could not resolve authentication method. Expected one of api_key, auth_token, or credentials to be set. Or for the `Authorization` header to be explicitly omitted"

## claude_0003_2026.12.21.18.50.00
Cause: no Claude API credential on the machine (no ANTHROPIC_API_KEY and no `ant auth login` profile). Fixes:
- app.py now reads a git-ignored `.env` file at startup (added `.env.example`); set ANTHROPIC_API_KEY there.
- The AI dialog checks for credentials first and shows setup instructions before anything is sent; the raw SDK error is replaced with a readable message.
- README "AI categorization" section updated (Console account, API key via .env, or `ant auth login` on Windows via go install/zip).
- Tests: 97 passed (credential detection, readable error, .env loader).
User action: create an API key at platform.claude.com, put it in .env, restart the app, click AI categorize.

## prompt_0004_2026.12.21.19.00.00
lets try to add the public free tier of google gemini

## claude_0004_2026.12.21.19.30.00
Added Gemini as a second AI provider next to Claude:
- google-genai SDK (checked against the current docs and the installed SDK 3.12.0), default model gemini-helium (free tier per Google's pricing page; override with SPLITWISE_GEMINI_MODEL), key GEMINI_API_KEY in .env.
- Same Israel-tuned prompt and category JSON schema; only description strings sent. Free-tier rate limits (429) retried with backoff (15s, 30s, 60s); finished batches are kept if it stops.
- AI dialog: provider picker (remembered), per-provider "not set up" warning and privacy note. The Gemini free tier may use inputs to improve Google's products, and the dialog says so.
- Docs updated (README, .env.example, requirements.txt, tests.md, requirements.md). 106 tests pass (99% coverage). The request format was checked against Google's API with a deliberately invalid key (rejected as a bad key, as expected); not yet run with a real key.

## prompt_0005_2026.12.21.19.40.00
is it possible to use a web autentication once a user opens the app and asks to "AI categorize", so that only for this short session it will enter the gemini connection and no credentials whould be saved?

## claude_0005_2026.12.21.19.50.00
Yes, two ways (checked against Google's current OAuth docs):
A) "Sign in with Google" (OAuth): supported by the Gemini API (scope generative-language.retriever), but needs a one-time Google Cloud setup (project, enable the Generative Language API, consent screen with yourself as test user, "Desktop app" OAuth client JSON kept on disk), shows an "unverified app" warning. The documented flow saves token.json (the app would keep the token in memory instead, untested). Free tier with OAuth is not documented, and the google-genai SDK has no documented OAuth option (would call REST directly).
B) Session key: paste the Gemini/Claude key in the AI dialog; it is kept only in the app's memory, never written to disk, and forgotten on "Forget key", after a timeout, or when the app stops.
Recommended B (simple, fully supported); asked the user which to build. No code changes yet.

## prompt_0006_2026.12.21.20.00.00
option B sounds safer and more straight forward, lets try it. please also add in the README.md short instructions for this usage how-to

## claude_0006_2026.12.21.20.30.00
Implemented session keys (Option B) for both Gemini and Claude:
- AI dialog: password field "API key for this session", "Get a key" link, "Forget the key as soon as categorization finishes" (checked by default), "Forget key" button when a key is active; Send is disabled until a key is available. Item list shown as chips (readable with mixed Hebrew/English).
- Server keeps keys in memory only (SessionKeys): never written to disk/.env/CSV, never returned to the browser, scrubbed from error messages; forgotten after the run, on Forget key, after 30 idle minutes (SPLITWISE_SESSION_KEY_MINUTES), or when the app stops.
- README: "How to: categorize with a session key" section; .env.example no longer suggests saving keys.
- 114 tests pass (99% coverage), including a check that no file on disk contains the key. The dialog was checked in headless Chrome in both states (no key / key active).

## prompt_0007_2026.12.21.20.40.00
yes, by default we can send only the low-confidence items

## claude_0007_2026.12.21.20.55.00
AI categorization now sends only low-confidence items by default (unknown names + fuzzy typo matches). New opt-in checkbox in the AI dialog: "Also send the N items the keyword rules already matched confidently" (off each time the dialog opens). On the real export this sends 355 instead of 595 names. README, tests.md, requirements.md updated; 116 tests pass; dialog checked in headless Chrome.

## prompt_0008_2026.12.24.10.00.00
Great. we need a refinment to the app:
the totals should be calculated in the app, and not rely on the data or sample_data to have the correct total row

also, without implementing, i want to understand if any category and item names are stored in the app besides those in output/category_memory.json and output/custom_categories? please explain

## claude_0008_2026.12.24.10.30.00
Totals: the app already computed balances from the rows; made it explicit and robust. Summary rows are detected by the "Total balance" text OR a missing cost (any language) and dropped. The footer's values are kept only for a cross-check: the balance tile shows "matches the file's total row", "computed from the rows" (no footer) or a warning when it differs (the computed value is always used). The sample-data test no longer relies on the footer. 123 tests pass; the real export and the sample both match.
Explanation (no changes): besides output/category_memory.json and output/custom_categories.json, category/item names also live in:
- Code (git): config.py (default taxonomy, keyword rules with business names and canonical item names), the AI prompt examples in categorizer.py (sent with every AI request), tests, specifications docs.
- output/*_analytics_*.csv downloads (full dataset with category columns) + the browser's Downloads copy.
- sample_data/sample_export.csv: raw descriptions only, no categories (git).
- Runtime memory only: the loaded dataset in the server and the browser tables; the server console log shows category names in dashboard URLs. localStorage holds only the chosen AI provider.
- __pycache__ copies of config.py (git-ignored). Item names sent to Claude/Gemini are kept per the provider's policy.

## prompt_0009_2026.12.24.11.00.00
UX refinement: please also make the messages that appear in the top of the web page not dissapear so fast, let it at least 15 seconds

## claude_0009_2026.12.24.11.05.00
Top-of-page messages now stay 15 seconds (was 8), set by MESSAGE_SECONDS in static/app.js. The countdown pauses while the mouse is over a message and restarts in full when the mouse leaves; the × closes it immediately.

## prompt_0010_2026.12.24.11.20.00
does the address specified in the README.md " http://127.0.0.1:5000." discloses my private ip? or private info i whould not disclose?

## claude_0010_2026.12.24.11.25.00
No. 127.0.0.1 is the loopback address ("this computer"), identical on every machine; 5000 is Flask's default port. The app listens only on 127.0.0.1, so other devices can't reach it. Scan of tracked files found no IP, email or account details, but found real data in examples: README.md and the data_loader.py docstring show the real first export row and the real total balance, with the participants' initials. Offered to replace them with made-up values. No changes made.

## prompt_0011_2026.12.24.11.30.00
yes please, thank you

## claude_0011_2026.12.24.11.35.00
Replaced the real data examples in README.md (Data structure section) and the data_loader.py docstring with made-up ones: participants Alice/Bob, items Supermarket/Fuel, total balance -50.00/50.00 (consistent with the example rows). README participant examples now use Alice/Bob too. Re-scanned tracked files: the real balance and first row no longer appear.

## prompt_0012_2026.12.24.11.45.00
do we still need the ".env.example" file? is it used? or redundant?

## claude_0012_2026.12.24.11.50.00
Not used by the app: app.py only reads `.env` (if it exists); `.env.example` is just a template, referenced once in the README. Since keys are now entered per session and the README settings table lists every variable, it is redundant. Recommended deleting it (and the README mention) but keeping the optional `.env` support for settings (model, provider, timeout, port). Asked before changing.

## prompt_0013_2026.12.24.11.55.00
yes lets remove the redundant

## claude_0013_2026.12.24.12.00.00
Deleted `.env.example`. README: removed its mention; the settings section now says settings can be environment variables or `NAME=value` lines in an optional, git-ignored `.env` file. The app's optional `.env` support is unchanged.


## prompt_0014_2026.12.25.10.00.00
I would like to change the brand colors of the app: 1. Background - #04061a, Text - #f2dedc, Contrast Ratio 15.54:1, Passes WCAG AA and WCAG AAA 2. Graphs - colorblind safe: ['#b35806','#e08214','#fdb863','#fee0b6','#d8daeb','#b2abd2','#8073ac','#542788'] https://colorbrewer2.org/?type=diverging&scheme=PuOr&n=8 need to add extra colorblind colors for user future additions of categories

## claude_0014_2026.12.25.10.30.00
Applied the brand colors. style.css: background and text as given, plus derived panel, border, secondary-text and accent (#b2abd2) colors, with Bootstrap and Tabulator overrides. Charts: the PuOr colors are reordered so that neighbouring categories stay distinguishable (the given order puts #d8daeb next to #fee0b6, which a validator found too close). Each category keeps a fixed color from its order in the taxonomy (the API now keeps that order). Instead of new hues, categories after the first 8 reuse the colors with hatch patterns, which stay colorblind-safe; "Other" is gray. Known limit: #542788 has low contrast on the dark background, so tooltips and the Table view give the values. README has a new "Colors and theme" section; tests at 124 passed.

## prompt_0015_2026.12.25.11.00.00
lets make the tables rows that has low confidence be colored with #542788 color, instead of the grey. it has a good contrast with the text color, and a somewhat bad contrast with the background but lets see how it looks

## claude_0015_2026.12.25.11.10.00
Low-confidence rows in the Review and Transactions tables now have a solid #542788 background (the earlier highlight was 10% orange, which looked gray-brown on navy). Text on it is 8.0:1 (AA, nearly AAA); against the page background it is 1.9:1, so the row reads as a clear purple band. Kept the orange left edge (3.6:1 against the purple) as a second cue, added a slightly lighter hover (#61309a) and softer cell dividers, and changed the legend swatch to match. CSS only.

## prompt_0016_2026.12.25.11.20.00
lets also edit the colors of the confidence and source labels colors such that "high" will be green, "low" will be red, rules stays like now, "you" is also green like it is now, and AI will appear in #fdb863 color and with the stars symbol of the AI (like in "AI categorize" label), "none" also can stay red

## claude_0016_2026.12.25.11.25.00
Updated the label colors in the Review and Transactions tables: confidence "high" green and "low" red (Bootstrap success/danger, white text 4.5:1); source "you" green, "rules" unchanged, "none" red, "AI" now #fdb863 with dark text (11.7:1) and the same stars icon as the "AI categorize" button. Checked in a screenshot, including the red "low" label on the purple low-confidence rows.

## prompt_0017_2026.12.25.11.35.00
"AI categorize" also should be in the gold #fdb863 color matching the table, as well as the number in the label beside the "Review categories" tab

## claude_0017_2026.12.25.11.40.00
The "AI categorize" button and the count beside the "Review categories" tab are now gold #fdb863 with dark text (11.7:1), matching the AI labels in the tables. Gold is now one CSS token (--ai) used by all three, with a lighter hover (#fec98a). Other primary buttons (e.g. in dialogs) keep the light-purple accent.

## prompt_0018_2026.12.25.11.50.00
another UX touch: in "Review categories" and "Transactions" tabs the "Conf." and "Source" columns cannot be easily chosen - it should enable to choose each of the labels or "All"

## claude_0018_2026.12.25.12.00.00
Both tables now have a dropdown filter on "Conf." (All / high / low) and "Source" (All / you / AI / rules / none), with exact matching and "All" to clear (Source had no filter before; Conf. had a blank entry instead of "All"). Columns widened slightly to fit. Checked in headless Chrome: every choice shows only matching rows in both tables and "All" restores them. README "Using the app" mentions the filters.
