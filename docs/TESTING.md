# Testing

## Samples and what good output looks like

All three share `samples/backlog.json`, which contains two overlapping items (FER-108 and FER-112) and one vague item (FER-119). The company and people are fictional.

### 1. Sprint planning notes (`meeting_notes.txt`)

Tests noise, a reversed decision and backlog overlap. Good output:

- has 4 to 5 requirements: double charging, CSV export, faster search, refund approval (respecting filters may be separate)
- gives double charging **high** priority, because of the money and the 20 November deadline
- says CSV, never Excel
- links the export to FER-101 as **extends**, because that item ignores filters
- puts dark mode out of scope and asks who approves refunds when the manager is away
- reports that FER-108 and FER-112 overlap

### 2. Returns portal spec (`returns_portal_prd.pdf`)

Tests PDF reading, completeness and numeric limits. Good output:

- has all 8 requirements (9 if one is split)
- keeps 30 days, 10 seconds and 7 years
- leaves out exchanges and international returns
- asks who pays for the label

### 3. Vague stakeholder email (`vague_email.txt`)

Tests restraint. Good output:

- has 1 to 2 requirements, chiefly Microsoft sign-in for Halden Group, at **high** priority
- has at least 2 open questions, for example about what "modern" and "reporting" mean
- has **no** story about adding AI or modernizing the look

## How it was tested

| Method | What it covers | Result |
| --- | --- | --- |
| `python -m pytest` | Bad files, quality checks, the repair loop, API failures, password protection, all samples offline | 52 of 52 passed |
| Browser run | Samples, PDF, errors, export, links, dark mode, phone width | Worked |
| `python scripts/evaluate.py --offline` | Expectations above, keyword baseline | 17 of 21 met |
| `python scripts/evaluate.py` | Expectations above, live Gemini (or `--claude`) | **Not run yet: needs an API key** |

The provider tests use imitation API responses. They cover the requests we send and how failures are handled. They can't prove that the live services accept those requests, and they don't show how good the stories are.

### Live run

Add a key, run `python scripts/evaluate.py`, and read the files it writes to `results/`. A pass from the script isn't enough on its own, because it can't judge whether a story reads well.

| Date | Model | Score | Notes from reading the output |
| --- | --- | --- | --- |
| | | | |

## Reflection

### What worked well

- **The keyword baseline shows what AI is needed for.** On the meeting notes it turned "OK, I have to run for that train" into a requirement, missed that dark mode was deferred, and rated double charging medium. Rules see words, not intent.
- **Checks in code made the AI step testable.** The repair loop could be tested without calling a model.
- **Defining good output early** gave the prompts a target and exposed what the samples needed to contain.

### What to improve

- **Broader evaluation.** Three samples written for this project are too few. Real, anonymized notes would be a better test, run several times each, because output varies.
- **Editing in the app.** Users can export stories but can't correct them on the page.
- **Tracker integration.** Reading from and writing to Jira or GitHub Issues would remove the JSON step.
- **Large backlogs.** The whole backlog goes into the prompt, up to 300 items. Beyond that, a search step should pick the relevant items first.
- **Scanned PDFs.** They are rejected with a message; OCR would support them.
- **Quote checks have a limit.** They prove that the words exist, not that the requirement interprets them correctly. A person still needs to review.
