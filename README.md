# UAE Home Utility Insight

Understand a TAQA electricity and water bill. The app reads the PDF, checks that its numbers add up, compares hourly usage with the weather, and explains the results in plain language.

It runs on your own computer. It is a prototype: it does not connect to a live meter.

## Quick start

You need [uv](https://docs.astral.sh/uv/), which also installs Python.

```sh
uv sync
uv run utility-insight
```

Open <http://127.0.0.1:8765>.

AI features are optional. To turn them on, copy `.env.example` to `.env`, add your OpenAI key, and restart.

## What it does

| Step | What happens | Uses AI? |
|---|---|---|
| 1. Upload a bill | Extracts each value with the page and line it came from | Only if a page is unreadable and a key is set |
| 2. Review | Checks every total. Missing values are flagged, never guessed | No |
| 3. Location | Finds coordinates, which you confirm, to get matching weather | No |
| 4. Readings | Loads your hourly CSV, or simulates a week from the bill | No |
| 5. Results | Finds usage patterns with fixed rules, then explains them | Only the explanation |

## Project structure

```text
app/utility_insight/
  main.py       Builds the app and starts the server
  config.py     Paths and settings
  api/          HTTP routes: receive a request, call a function, return JSON
  workflows/    Multi-step processes: extract a bill, create a simulation, get advice
  core/         Calculations and rules. No network, no web framework
  services/     Everything external: OpenAI, weather, maps, PDFs, files
  reports/      Charts
  schemas/      Shapes of incoming requests
  prompts/      Instructions for the AI model
  data/         TAQA tariff reference
  web/          The web page
playground/     Command-line scripts for experiments
tests/          Automated tests
docs/           Architecture and data reference
```

See [docs/architecture.md](docs/architecture.md) for how the parts connect and why.

## Development

```sh
uv run pytest          # tests; they need no network or API key
uv run ruff check      # code quality
uv run ruff format     # formatting
uv run mypy            # types
```

GitHub runs the same checks on every pull request.

## Privacy

| Service | What is sent | When |
|---|---|---|
| OpenAI | Usage totals, charges and weather. Never the PDF, name, address or account number | When you ask for advice |
| OpenAI | An image of the address area, or of a whole page, **which may show personal details** | When that text is unreadable, local OCR fails or does not apply, and a key is set |
| OpenStreetMap | The place name before the first comma | When you search for a location |
| Open-Meteo | Coordinates and dates | After you confirm the location |

Bills are not saved. Generated files in `outbox/` and weather in `.weather-cache/` stay on your computer, and Git ignores them.

## Limitations

- Extraction is written for TAQA's bill layout. Other layouts need manual entry.
- Cost estimates scale the bill's average price per unit. They are not a tariff calculation.
- Night-time alerts are a simple rule, not a validated fault detector. They cannot prove a leak.
- Simulated readings are synthetic. Their hourly shapes are assumptions.
- AI explanations have not been formally evaluated and can be wrong.
- Local OCR needs macOS with the Xcode Command Line Tools.
