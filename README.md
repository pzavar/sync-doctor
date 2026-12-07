# Sync Doctor for Ramp

Sync Doctor turns a batch of failed Ramp to NetSuite syncs into a short list of fixes, ranked by how many failures each one clears, with the person who owns each fix.

**[Try the live app](https://ramp-sync-doctor.streamlit.app/)**. No sign-up. A sample customer is built in.

![Sync Doctor results: 60 failed syncs come down to 7 fixes](docs/screenshot.png)

## The problem
Ramp syncs card spend, bills, and reimbursements into NetSuite. When a sync fails, NetSuite sends back a raw error, and Ramp shows it one transaction at a time. Ramp's help center explains dozens of these errors, each in its own article. So a controller with 40 failed syncs two days before month-end has to work out which article fits each error and who on the team can fix it. Often many of those failures share one setup problem, but nothing shows that. Accounting sync issues also come up often in Ramp's G2 reviews.

## What Sync Doctor does

The app has three tabs. Each one answers a single question.

| Tab | The question | On the Northwind sample |
|---|---|---|
| **Batch triage** | Which few fixes clear the most failures, and who owns each one? | 60 failed syncs come down to 7 fixes. One Ramp setting, the Northwind UK subsidiary mapping, clears 25 of them ($108,763). |
| **Pre-flight** | What will fail next month, before anything syncs? | 6 of 12 December transactions would fail ($4,973). One is a new entity, Northwind Germany, that nobody mapped: the UK problem again, caught early. |
| **Diagnose one error** | What does this error mean, and how do I fix it? | Paste a NetSuite error and get the cause and the fix. |

Every fix comes with:
- **An owner:** Ramp admin, NetSuite admin, AP team, or Controller. The controller can send each fix to the right person instead of working it themselves.
- **The cause** in plain language.
- **Numbered steps** to fix it.
- **A link** to Ramp's help article for that error.

Northwind Labs is a fictional company on NetSuite OneWorld with US, UK, and Canada subsidiaries. You can also upload your own CSV of failed syncs.

## Why it matters

- **For the customer:** a pile of errors becomes a short to-do list with an owner on every item, ranked so the first fix always helps most. Month-end close stops waiting on sync errors.
- **For Ramp:** the same fix lists could make sync-error tickets faster to resolve. Pre-flight could run during onboarding, so a new customer's first sync doesn't fail.

## Rules give answers, the AI gives suggestions

Known errors are matched by rules, so the answer is exact and the same every time. When an error matches no rule, an AI (Claude Haiku) picks the closest known cause or says "unknown". It never writes fix steps, and the app labels its pick as a suggestion, with its reason.

I tested the AI on 12 hand-made cases before deciding how much to trust it:

| Cases | Correct picks | Correct declines | Wrong picks | Missed |
|---|---|---|---|---|
| 12 | 7 | 3 | 2 | 0 |

Both wrong picks scored 0.90 confidence or higher, as high as the right ones. A confidence cutoff can't separate right from wrong, so in this app the AI only ever suggests. Both wrong picks were QuickBooks errors that look like NetSuite ones. That doesn't come up in real use, because Sync Doctor only reads Ramp to NetSuite errors. Full results and method: [docs/ai_validation.md](docs/ai_validation.md).

## How it works
- **Catalog** ([data/catalog.csv](data/catalog.csv)): 24 known errors across 8 categories. Each has a regex, an owner, a cause, fix steps, and a Ramp help link. Every other part reads from it.
- **Rules matcher** ([engine/matcher.py](engine/matcher.py)): tries each regex in order, and the first match wins. Values in the error, like a field name or account number, are pulled out for grouping.
- **AI fallback** ([engine/ai_fallback.py](engine/ai_fallback.py)): runs only when no rule matches. Three guards:
  1. The API's structured output limits the answer to a catalog ID or "unknown".
  2. The code re-checks the ID and drops anything under 0.85 confidence.
  3. The app shows every AI match as a labeled suggestion, never as an answer.
- **Grouping** ([engine/grouping.py](engine/grouping.py)): failures are the same problem when they match the same catalog row and the same value. For example, 25 subsidiary errors for Northwind UK are one fix. AI-suggested rows get their own groups.
- **Pre-flight** ([engine/preflight.py](engine/preflight.py)): checks spend against entity mappings, accounts, vendors, open periods, and required fields. Its output has the same shape as triage, so grouping and the fix cards work on both.
- **App** ([app.py](app.py)): Streamlit, with three tabs. The `engine/` folder never imports Streamlit, so it's testable on its own.

The app works without an API key; the AI is simply off. With a key, AI answers are cached, failed calls are not, and each visitor is capped at 25 AI calls per session.

## Run it locally
Requires Python 3.11 or newer.
```
git clone https://github.com/pzavar/sync-doctor.git
cd sync-doctor
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
Optional, to turn the AI on: create `.streamlit/secrets.toml` containing `ANTHROPIC_API_KEY = "your-key"`. This file is gitignored.

Run the tests with `python -m pytest -v`. Re-run the AI validation with `python -m scripts.validate_ai`, which makes 12 API calls.

## Disclaimer
Independent project. Not affiliated with Ramp or Oracle NetSuite. All data is synthetic. Causes and fix steps are written for this tool, not copied from Ramp. Every card links to Ramp's official help article.
