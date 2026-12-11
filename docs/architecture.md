# Architecture

## How the parts connect

```mermaid
flowchart TD
    Browser["web/ (browser)"] --> API["api/"]
    API --> Workflows["workflows/"]
    API --> Core["core/"]
    API --> Services["services/"]
    Workflows --> Core
    Workflows --> Services
    Workflows --> Reports["reports/"]
    Services --> External["OpenAI, Open-Meteo, OpenStreetMap"]
    Services --> Core
    Reports --> Core
    Reports --> Services
```

`core/` holds the calculations and makes no network calls, so they can be tested quickly and exactly.

## The three workflows

**Extract a bill** (`workflows/extract_bill.py`)

```mermaid
flowchart LR
    PDF --> Text[Read text] --> Rules[Extract with rules] --> Q{Readable?}
    Q -- yes --> Check[Reconcile totals]
    Q -- no --> OCR[Local OCR] --> V[OpenAI vision, if a key is set] --> Check
```

The cheapest and most private method comes first. A value read by AI never replaces one read from text: a disagreement is marked for a person to review. The diagram shows the address; other pages with almost no text go straight to vision.

**Create a simulation** (`workflows/create_prototype.py`): fetch weather, simulate a normal week and a test week, then save CSVs and charts.

**Generate advice** (`workflows/generate_advice.py`): check the bill, fetch weather if possible, build a summary without personal details, and ask the model.

## Decisions

### AI explains; it does not calculate

All numbers come from ordinary code, which is exact and testable. The model receives finished results and explains them. Its reply must match a fixed format, and is checked again on arrival.

### One privacy boundary

Advice requests are built only in `core/advice_context.py`, from a list of permitted fields. A new field stays private unless someone adds it there. A test confirms that personal data is dropped.

### Missing data is shown, not invented

A missing total, hour or temperature becomes "needs review" or an error. Guessing would make the results look more certain than they are.

### Layout from GenAI Launchpad, without its infrastructure

The folder layout follows Datalumina's GenAI Launchpad. None of its source code is included.

Launchpad also provides a task queue, a database and a workflow engine. They suit a server handling many events. This app has one user, saves no accounts, and runs three short workflows, so plain functions are easier to read and test. If it became a hosted service, the workflows are where a queue would connect.

### Local only

The app has no login, so it accepts connections only from this computer. It also rejects requests that other websites try to send through the user's browser.

## Errors

Raise `InsightError` for a problem the user can fix; its message is shown to them. Any other exception is logged as a bug, and the user sees a generic message.
