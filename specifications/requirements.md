# SplitwiseAnalytics app requirements
SplitwiseAnalytics application receives Splitwise app collaborative expencses file and displays analytics of the data for personal financial management. 

## App
Use open-source Python Flask to create a web page app interface. Let me know if other tool is more appropriate for app tasks.
App should be able to be ran by running 'python app.py' from SplitwiseAnalytics module. 

## UI
UI should be nice, dark mode, can use bootstrap for instance. It will be refined during versions to be user freindly and convinent.  
- Brand colors: background #04061a, text #f2dedc (15.54:1). Charts use the colorblind-safe ColorBrewer PuOr 8 palette; categories added beyond 8 reuse the colors with hatch patterns. Low-confidence table rows use #542788 (text on it 8.0:1) with an orange left edge. Labels: confidence high = green, low = red; source "you" = green, "rules" = neutral, "AI" = #fdb863 with the AI stars icon, "none" = red. Gold #fdb863 marks everything AI-related: the "AI categorize" button, the AI source labels, and the count beside the "Review categories" tab.
- Messages at the top of the page stay at least 15 seconds (paused while hovered) and can be closed with ×.

## README.md requirements
readme.md should contain:
- How to run the app
- Data structure and short explanation of the Splitwise app output, which is the SplitwiseAnalytics app input, as well as the additional fields this app creates. 

## tests covarage requirements
- Should contain tests folder with a good test coverage for the app, with a tests.md file that explains how to run the tests and tables that shortly explains the tests coverage. 

## General note / context: 
context.md

## Path & Structure:
- Data folder contains export.csv file, an output file from Splitwise app.
- Create a shortened data file with a fixed round amount for each expense item for testing and displaying sample data app. this file should be in git for now. (Done: sample_data/sample_export.csv, every 7th row, cost 100, regenerate with scripts/make_sample_data.py.)
- Git ignore: add git ignore for data folder content, as well as cache files. tell me if there any more files should be ignored from git.
- requirements.txt file should specify the dependencies and the packages required for the app.
- Output folder should be created and git ignored for app deliverables. 

## App General Features:
An application for visually display, group and analyse collaborative spendings, that makes:

1. User upload data file from Splitwise app, or SplitwiseAnalytics downloaded file (with more fields), or use by default the sample_data from within the app. 

2. Display a table of the data and the categories
- Another field of actual date affiliation should be added and enable the user to modify. 
- Another field of who actually paid the cost per row. 

3. Displays plots of total spendings by month and overall, from and to specific dates
- mainly use of bar plots, but can consider more appropriate visuals.

4. Displays plots of the balances for each participant (overall in dataset)

5. Categorizes items using AI API to groups, and displays categorized dataset for modifications and corrections by user. 
- AI API should make the best guess of categories, even for spelling error items, but highlight the items that are not confidently identified. 
- 3-identifier categories (category, sub-category, and sub-sub category), the latter is a classified repetitive item (e.g. a specific supermarket name).
- User can add a new category and sub-categories for an item. 
- User can modify categories. 
- User modifications should be adjusted and seen in the visual graph displays. 
- Supports english and hebrew items and categories. 
- Must recognize well-known Israeli businesses even when shortened or misspelled (e.g. ניצת = ניצת הדובדבן, קוק&בייק = Cook & Bake, חצי יינן = חצי חינם, שייק = Shake, טרנזיט = Transit). Offline: keyword list + fuzzy typo matching (flagged low confidence). AI: prompt tuned for Israeli businesses, typos and transliterations.
- Initial supported groups: Groceries, Home/Rent, Home/Bills, Home/Other, Car/Maintenance, Car/fuel, Restaurants, Vacations, Home/Streaming, Home/Internet, Home/Music (should be in a config file in the code)

5. User might download the modified dataset for future use in the app or outside it. 


## Data context:

input data fields (whithout the app modifications): Date,Description,Category,Cost,Currency,YB,KB

- 'Description' is the item that should be classified by AI, and only the name of the item should be evaluated separately by any AI remote assistance, so that no sensitive data will leak and no aggregated data exposed - important!
- Input 'Category' field is non informative and should be neglected. New classifications should appear in new fields with new informative identifiers. 
- 'YB' and 'KB' are examples of participants in the collaborative expenses share in the Splitwise source app. The values indicates who paid the cost and who owes whom. 

## Data preparation:
- Skip blank lines and summary rows ('Total balance' or any row without a cost); parse dates and numbers; BOM tolerated.
- All totals and balances are computed by the app from the expense rows. The file's 'Total balance' row is never relied on; if present it is only cross-checked (match / mismatch warning / no footer).
- Participants = all columns after 'Currency' (any number of participants is supported).
- Participant value = net (paid share - owed share); positive means that person paid. 'PaidBy' = largest positive net, else 'Unknown' (e.g. 0/0 rows).
- Splitwise 'Payment' rows (settle-ups) are flagged 'IsPayment' and excluded from spending (kept in balances).
- 'AffiliatedMonth' (YYYY-MM) defaults to the expense month and is user-editable; all monthly analyses use it.
- Categorization per unique description: user memory -> cached AI answers -> keyword rules -> (on demand) Claude AI.
- Re-uploading a SplitwiseAnalytics file keeps all added fields.

## Analysis plots:
- Filters for all plots: affiliated-month range (+3M/6M/12M/All presets), categories, amount perspective (total shared cost, or a participant's share).
- KPI tiles: total spending, monthly average, number of expenses (+ low-confidence count), current balance.
- Spending by month: stacked bars by category.
- Spending by category: horizontal bars with share %.
- Category > Sub-category > Item: sunburst (drill-down).
- Top items (sub-sub category): horizontal bars.
- Who paid, by month: grouped bars per participant.
- Balance over time per participant (whole dataset); final value equals the Splitwise total balance.
- Every chart has a table view toggle.

## Decisions log
- 2026-12-21: AI provider = Claude (Anthropic API, model claude-opus-5-5, configurable via SPLITWISE_AI_MODEL); offline keyword rules as fallback so the app works without AI.
- 2026-12-21: Privacy = only deduplicated description strings are sent, in batches of ~50; the user sees and confirms the exact list before sending.
- 2026-12-21: Actual date affiliation granularity = month (YYYY-MM).
- 2026-12-21: User corrections (and AI answers) are remembered across sessions in output/category_memory.json; user decisions are never overwritten or re-sent to AI. Custom categories in output/custom_categories.json.
- 2026-12-21: UI = Flask + Bootstrap 5 dark + Plotly.js + Tabulator (editable tables). Sample data in sample_data/ (tracked; data/ is git-ignored).
- 2026-12-21: Suggested categories added beyond the initial list (pending your approval): Car/Parking, Health/Pharmacy, Health/Medical, Shopping/Clothing, Shopping/Sports, Shopping/Online, Transport/Public Transport, Transport/Taxi, Gifts, Leisure, Other.
- 2026-12-21: Added known Israeli businesses to the keyword rules, fuzzy typo matching (min similarity 0.75, keywords of 6+ letters, low confidence), and an Israel-specific AI prompt. Gemini as an alternative/extra provider: under discussion.
- 2026-12-21: Added Google Gemini (free tier, google-genai SDK, model gemini-helium, key GEMINI_API_KEY) as a second AI provider selectable in the AI dialog. Same prompt, JSON schema and names-only privacy rule; 429 retries with backoff. Note: free-tier content may be used by Google to improve its products (shown in the dialog).
- 2026-12-21: AI keys are entered per session in the AI dialog (Option B): kept in memory only, never written to disk/.env/CSV or returned to the browser; forgotten after the run (default on), on 'Forget key', after 30 idle minutes, or when the app stops. .env keys remain an optional, discouraged alternative.
- 2026-12-21: By default only low-confidence items (unknown + fuzzy typo matches) are sent to the AI; items the keyword rules matched confidently are sent only if the user ticks the opt-in in the AI dialog. On the real export: 355 instead of 595 names.
- 2026-12-25: Brand colors applied. PuOr 8 is reordered for charts (checked with a color-vision validator: neighbours stay apart), starting with #e08214 and ending with #542788. Each category gets a fixed color from its order in the taxonomy, so colors don't change with filters. Categories 9 and on reuse the colors with patterns (/, x, ., ...). "Other" is gray #5c6075. #542788 has low contrast on the background, so tooltips and the table view give the values.
- 2026-12-24: Totals are computed only from expense rows; the file's total row (if any) is a cross-check shown on the balance tile, with a warning when it differs.
