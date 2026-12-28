# SplitwiseAnalytics
SplitwiseAnalytics application receives Splitwise app collaborative expenses file and displays analytics of the data for personal financial management. Importantly, it enables the user to automatically classify items with AI categorizer (API key required). 

# Tools
Build using Claude code (mostly Opus 5.5, Medium effort) within VSCode environment,
Designs, context, and promps log in SplitwiseAnalytics/specifications. 


## How to run

```bash
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000. The app starts with the bundled sample data
(`sample_data/sample_export.csv`). Use **Upload CSV** to load your own Splitwise export
(e.g. a file from `data/`) or a file previously downloaded from SplitwiseAnalytics.

Optional settings: set them as environment variables, or put `NAME=value` lines in a `.env` file in
the project folder (git-ignored, read at startup):

| Variable | Default | Meaning |
|---|---|---|
| `PORT` | `5000` | web server port |
| `FLASK_DEBUG` | unset | `1` = auto-reload + debugger |
| `SPLITWISE_AI_MODEL` | `claude-opus-5-5` | Claude model used for categorization |
| `SPLITWISE_AI_EFFORT` | `low` | Claude effort level (`low`…`max`) |
| `SPLITWISE_SESSION_KEY_MINUTES` | `30` | idle minutes before a pasted session key is forgotten |
| `SPLITWISE_AI_PROVIDER` | first one with a key | default provider in the AI dialog: `claude` or `gemini` |
| `SPLITWISE_GEMINI_MODEL` | `gemini-helium` | Gemini model used for categorization |
| `SPLITWISE_ANALYTICS_OUTPUT` | `output/` | where downloads and category memory are stored |

### AI categorization (Claude or Gemini)

The app works without AI: keyword rules (`splitwise_analytics/config.py`) categorize the common
items and tolerate small typos. For the rest, click **AI categorize** and use Claude or Gemini
with an API key you paste **for this session only**.

#### How to: categorize with a session key (recommended)

1. Get an API key (one time):
   * **Gemini (free tier):** https://aistudio.google.com/apikey → *Create API key*.
   * **Claude (paid):** https://platform.claude.com/keys/api-keys (needs a Claude Console account,
     billed separately from a claude.ai plan).

   Keep the key in your password manager. You can delete it there anytime.
2. Click **AI categorize** and choose the provider.
3. Paste the key into **API key for this session**. Leave **Forget the key as soon as
   categorization finishes** checked for a one-off run.
4. Check the list of item names that will be sent, then click **Send to AI**. By default only
   **low-confidence** items are sent: unknown names and typo matches. Items the keyword rules
   matched confidently stay on your computer unless you tick *Also send the items the keyword
   rules already matched confidently*.
5. When it finishes, review the highlighted items in **Review categories**.

Where the key lives: only in the running app's memory. It is never written to disk, `.env`, the
category memory or the downloaded CSV, and it is never sent back to the browser. It is
forgotten when categorization finishes (if that box is checked), when you click
**Forget key**, after 30 minutes without use (`SPLITWISE_SESSION_KEY_MINUTES`), or when you
stop the app.

**Gemini free tier:** limits (requests per minute and per day) are per Google project. The app
waits and retries when it hits them, and keeps finished batches if it has to stop. On the free
tier **Google may use the item names you send to improve its products** (the paid tier doesn't).

**Alternatives** (not needed with session keys): a key in a git-ignored `.env` file
(`ANTHROPIC_API_KEY=...` / `GEMINI_API_KEY=...`), or `ant auth login` for Claude.
These are saved on your computer, so session keys are the safer choice.

**Privacy:** before anything is sent, the dialog lists the exact item names that will be sent.
Only unique description strings are sent (by default only low-confidence ones), in batches of 50. No dates, amounts, participants,
currencies or counts are sent. Answers are cached in `output/category_memory.json`, so an item
is never sent twice, and items you categorized yourself are never sent.

## Using the app

* **Dashboard**: filter by month range (based on *affiliated month*), categories, and amount
  perspective (*total shared cost* or *one participant's share*). Every chart has a **Table**
  toggle.
* **Review categories**: one line per unique description, with low-confidence items highlighted
  and listed first. Edit the category, sub-category or item, or press ✓ to confirm a guess. Edits
  apply to every matching transaction and are remembered for future files.
* **Transactions**: all rows. Edit *Affiliated month*, *Paid by* and the categories. A switch
  controls whether category edits apply to all rows with the same description.
* In both tables, the **Conf.** and **Source** columns have a dropdown filter: *All*, or one
  label (high / low; you / AI / rules / none).
* **Categories**: the taxonomy with counts. Add categories and sub-categories (Hebrew is fine).
  You can also type a new category directly in a table cell.
* **Download**: the enriched dataset as CSV (UTF-8 with BOM so Excel shows Hebrew), also saved
  to `output/`. You can upload it again later to continue where you left off.

### Colors and theme

* Background `#04061a`, text `#f2dedc` (contrast 15.5:1, WCAG AAA). The other theme colors
  (panels, borders, secondary text, the light-purple accent) are derived from these and are
  defined once at the top of `splitwise_analytics/static/style.css`.
* Charts use the colorblind-safe ColorBrewer **PuOr** palette (8 colors), in an order chosen with a
  color-vision check so that neighbouring categories stay distinguishable. They are defined in
  `SERIES` at the top of `splitwise_analytics/static/app.js`.
* Each category keeps the same color in every chart and whatever the filters are. The color is
  set by the category's position in the **Categories** tab: the first 8 categories get the 8
  colors. Categories you add later reuse the colors with a stripe or dot pattern (`PATTERNS`),
  so they stay distinguishable, including for colorblind readers. *Other* is always gray.
* The darkest purple (`#542788`) has low contrast on the dark background. Hover tooltips and the
  **Table** toggle on each chart give the exact values.

## Data structure

### Splitwise export (input)

```
Date,Description,Category,Cost,Currency,Alice,Bob
<blank line>
2025-01-05,Supermarket,General,100.00,ILS,50.00,-50.00
2025-01-07,Fuel,General,200.00,ILS,-100.00,100.00
<blank line>
2025-01-31,Total balance, , ,ILS,-50.00,50.00
```

| Field | Meaning |
|---|---|
| `Date` | expense date (YYYY-MM-DD) |
| `Description` | free-text item name typed in Splitwise (Hebrew/English, typos). **The only field sent to the AI** |
| `Category` | Splitwise category; mostly `General`, so it is ignored, except `Payment` (settle-up rows) |
| `Cost` | full amount of the expense |
| `Currency` | currency code (e.g. ILS) |
| `<participant>` columns (`Alice`, `Bob`, …) | that person's **net** for the row = *paid share − owed share*. Positive: they paid and are owed money. Values in a row sum to 0 |
| `Total balance` row | Splitwise's final per-person balance. The app doesn't rely on it: every total is computed from the expense rows. The row (or any row without a cost) is dropped on load, and its values are only compared with the computed balances (the balance tile shows ✓ match, ⚠ differs, or "computed from the rows" when the file has none) |

Examples with cost 100: `Alice=50, Bob=-50` means Alice paid, split equally. `Alice=100, Bob=-100`
means Alice paid, all of it for Bob. `0, 0` means the split doesn't show who paid (*Paid by* = Unknown).

### Fields added by SplitwiseAnalytics (output)

| Field | Meaning | Editable |
|---|---|---|
| `AffiliatedMonth` | YYYY-MM the expense really belongs to (e.g. rent paid on 31 Oct for November). Defaults to the expense month; used by all monthly charts | ✓ |
| `PaidBy` | who actually paid: the participant with the largest positive net, or `Unknown` | ✓ |
| `IsPayment` | `True` for Splitwise settle-up rows (excluded from spending, included in balances) | |
| `MainCategory` | level 1, e.g. `Home` | ✓ |
| `SubCategory` | level 2, e.g. `Rent` (may be empty) | ✓ |
| `Item` | level 3: canonical repetitive item / merchant, e.g. `Stop Market` for "stop mrt", "סטופמרקט" | ✓ |
| `Confidence` | `high` / `low` (low = guess, highlighted for review) | via ✓ |
| `CategorySource` | `user` (you), `ai` (Claude), `rules` (keywords), `none` (uncategorized) | |

### Derived values (not stored)

* **Participant share** of an expense (the "*X's share*" perspective): with *Paid by* = P,
  `share = −net` for everyone else and `cost − net` for P. When the payer is unknown and every
  net is 0, the cost is split evenly.
* **Balance over time**: cumulative sum of each participant column, computed from the rows.
  If the file has a `Total balance` row, the app only cross-checks against it.

## Project layout

```
app.py                         entry point (python app.py)
splitwise_analytics/
  config.py                    paths, category taxonomy, keyword rules, AI settings
  data_loader.py               parse/normalize exports, add fields, CSV export
  categorizer.py               rules + memory + Claude categorization
  analytics.py                 aggregations for the charts
  web.py                       Flask routes / app state
  templates/, static/          UI (Bootstrap dark, Plotly, Tabulator)
sample_data/sample_export.csv  shortened sample (fixed amount 100 per row), tracked in git
scripts/make_sample_data.py    regenerates the sample from a real export
tests/                         pytest suite (see tests/tests.md)
data/                          your Splitwise exports (git-ignored)
output/                        downloads, category memory, custom categories (git-ignored)
```
