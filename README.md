# UAE Home Utility Insight

A local utility-bill review and simulation prototype. It does not connect to a live meter and does not send emails.

## Start

```sh
cd uae-home-utility-insight
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

Open http://127.0.0.1:8765. Upload a bill and review its extracted fields and reconciliation. The app fills the prototype form from the reviewed extraction; check period dates, timezone and consumption totals. Find and select the bill location, confirm it, then generate the prototype. Optionally upload real hourly readings or the editable simulated CSV. The app runs on localhost. Bill values and user edits in the page are session-only; generated CSVs and weather cache remain on disk.

### Extraction and privacy

Text extraction is local and remains format-specific. The app flags suspiciously encoded page-one text and tries local macOS Vision OCR (requires macOS and Xcode Command Line Tools) on a rendered address crop. OCR results are uncertain and require review. The address crop method is best-effort and will not suit every layout. On other systems, or when local OCR fails, configure optional OpenAI vision as follows:

```sh
cp .env.example .env
# Edit .env and add OPENAI_API_KEY; optionally change OPENAI_MODEL.
.venv/bin/python app.py
```

The app reads `.env` at startup; restart after changing it. Environment variables take precedence. **When visual fallback is needed and a key is configured, the page-one address crop, or a full page with no usable text, is sent to OpenAI.** A full page may include private identifiers. The request uses `store: false`; no API key, bill or page image is committed or written by the app. Visual results are not independently verified against a text layer. The model cannot prove unreadable values. If no key or network is available the app continues with local results and prompts for review. No OCR or model can convert historical charts into exact monthly or hourly tables.

Location lookup sends only the entered place name before the first comma to OpenStreetMap Nominatim. Searches are limited to the UAE, with city and town results displayed before administrative regions. Select a candidate, inspect its source and precision and confirm the match; a large administrative region is not necessarily the city. Coordinates are approximate when the result is a city, administrative area or district; they are not necessarily the property's location. A place with the same name can be elsewhere, so check the country and administrative area. If no location is available, enter a place or coordinates and time zone manually. Weather sends the confirmed coordinates, time zone and reading dates to Open-Meteo. Weather responses, including coordinates, are stored in ignored `.weather-cache/`; delete that directory to clear the cache. No unrelated household or location should be matched.

## Seven-day synthetic readings

After confirming a location, **Create 7-day prototype** fetches matching hourly weather and writes `prototype_readings.csv`, `simulated_tests.csv`, `temperature.csv` and a chart in `outbox/`, using a numbered suffix when any output name exists. It never silently overwrites edits. Each available utility gets 168 hourly records for the seven complete days ending at the exclusive bill-period end. The target is `bill consumption × 7 / billing days`. Hourly values are a synthetic distribution, not observed or chart-derived readings. Decimal allocation is rounded to 0.00000001 per interval; the final interval corrects the residual so the sum matches the computed target (subject to Decimal precision). A missing total omits that utility; a missing period or all totals prevents generation.

Electricity uses an illustrative low overnight floor, daytime cooling that rises above 24°C, and an evening peak. Water has a quiet night, morning and evening peaks, and optional 05:00 garden/tank activity. These shapes are assumptions, not measured household behavior. Complete hourly weather for the same location, dates and time zone is required by the app; missing weather stops generation rather than inventing temperatures. The clean prototype remains separate from the editable test file. The `night_water_leak` and `night_elec_increase` scenarios inject additive increases on the final three nights during 01:00–05:00; both may be selected together. `temperature_increase` adds an illustrative electricity increase proportional to temperatures above 24°C on the final three days; if no qualifying hot hours occur, no event is injected. `party_spike` adds a rising and falling electricity and water peak from 18:00–24:00 on day six. The test is never rescaled to the clean total. These patterns are synthetic examples, not proof of appliance faults, cooling failure, leaks or a party. Edit the test file with a spreadsheet or text editor, then upload it with the CSV picker. Leave `source=simulated` and the scenario/event labels intact. Your changes and labels are preserved on upload. Scenario names describe artificial patterns, not real faults.

Generate a plot with:

```sh
.venv/bin/python plot_simulated_tests.py simulated_tests.csv --baseline prototype_readings.csv --weather temperature.csv --output outbox/simulation.svg
```

The overview is exported as an SVG and a 300-dpi PNG with the same filename stem. The detailed SVG retains hourly points with hover labels. For numbered files pass the desired filename. All CSVs, plots, `.env`, PDFs and caches are ignored by Git and may contain private usage or location data.

### Use from Python

Run the standalone generator with a temperature CSV exported by the app. Use a **new** output directory to preserve existing files:

```sh
.venv/bin/python simulate_scenarios.py \
  --end '2025-01-08T00:00:00+04:00' --days 30 \
  --electricity 1200 --water 60 --weather weather.csv \
  --scenario temperature_increase --output-dir outbox/my_temperature_test
```

The values above are an invented example; the weather file must contain hourly `timestamp,temperature_c` rows covering the seven days before `--end`. Use `--scenario party_spike` for a gathering. `overview.svg` shows the whole week; `hourly_grids.svg` has seven detailed daily panels with labeled 00–23 grids. Hover over points for exact timestamp, value and scenario label. The `simulate_scenarios.run(...)` and `prototype.generate(...)` functions are also importable from Python. After editing test CSVs, rerun `plot_simulated_tests.py` with `--baseline`, `--weather` and `--detailed-output` to update the plots.

## Real meter CSV

A UTF-8 CSV needs `timestamp,utility,value,unit,kind`. For example (invented data):

```csv
timestamp,utility,value,unit,kind
2025-01-01T00:00:00+04:00,electricity,1.2,kWh,interval
2025-01-01T00:00:00+04:00,water,50,L,interval
```

Use an ISO 8601 timestamp aligned to the hour with the actual UTC offset for that local date. An interval timestamp is its starting hour. A cumulative timestamp is when the meter was read; adjacent hourly differences become intervals. Use `electricity` or `water`; `interval` or `cumulative`, consistently for each utility; kWh/Wh or m3/m³/L. Zero is valid. Negative values, duplicate instants, invalid units, mixed kinds and decreasing cumulative readings are rejected. Missing interval hours are reported and prevent projections; missing cumulative readings are rejected rather than inventing hourly values. Meter resets require correction. Missing periods outside the uploaded range cannot be detected.

## Weather and estimates

The selected coordinates and time zone are checked against reading offsets. Weather can also be fetched without loaded readings: select an inclusive date range (after reviewing a bill, the final seven bill days are filled in automatically). This displays weather only and does not invent consumption readings. When readings are loaded, their dates take precedence. The weather API returns hourly temperatures for the selected reading dates; the app shows a row for each unique reading hour and marks missing data. Historical temperatures are reanalysis estimates. Synthetic readings paired with historical weather remain simulations. A weather comparison requires eight complete matched days including seven previous days within 2°C; seven prototype days alone are insufficient.

Reading estimates use the reviewed bill’s utility total divided by its consumption as an average cost per unit, then scale the observed hourly average across the bill’s number of days. This includes the VAT shown in that bill. It is an indicative comparison, not a tariff schedule or exact future bill: tier allocations, taxes and other charges can change. Missing bill values or gaps prevent an estimate. A nighttime check compares the 01:00–05:00 readings of three complete recent nights with at least four earlier complete nights; all three must exceed the earlier average by 50%. These simple rules are not validated fault detection and cannot establish a leak, appliance fault or savings.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -v
BILL_PATH=/path/to/private-bill.pdf .venv/bin/python -m unittest discover -s tests -v
```

The optional private reference test reads the PDF without copying it into the repository. Unit tests mock network services; the live OpenAI path requires configured credentials and is not exercised by the suite.

## Tariff reference

`data/reference/taqa_tariffs.json` is the shared snapshot of the values supplied for this project. Use `tariffs.load_taqa_tariffs()` for raw values and metadata, or `tariffs.banded_tariff(category)` for rates in AED/kWh and AED/m³ and limits in kWh/day and m³/day. Numeric values load as `Decimal`; the helper rejects disputed and unsupported categories. The project currently has no Pydantic models or additional pricing modules.

The supplied `02-English.pdf` is a 2017 Water & Electricity Tariffs booklet. Its national-flat water Green limit is 700 L/day (0.7 m³/day), and its ADNOC entry appears on page 7. The 2017 booklet says costs may change annually; it does not establish that these rates remain current. The separately published [2025 TAQA booklet](https://www.addc.ae/en-US/residential/Documents/2025%20Tariff%20%28English%29.pdf) has the same residential flat limit but does not list an ADNOC rate. Check a category's rates and applicability for the relevant bill period before using them. The 2017 booklet does not specify VAT; the 5% VAT figure is recorded separately and must not be automatically added to published rates without confirming their VAT treatment. The reference bill's displayed VAT is reconciled independently.

Install test dependencies with `.venv/bin/pip install -r requirements-dev.txt` and run `.venv/bin/python -m pytest -q`.

## Friendly AI insights

Upload and review a bill and/or load readings, then select **Get AI insights**. The app prepares deterministic summaries of usage, recent daily totals, peak hours, reconciliation status and any explicitly stated year-over-year comparison. If a reading location is confirmed, it also attempts to retrieve matching weather; missing weather is reported and does not block advice. OpenAI receives those summaries and available weather comparisons. The PDF, full address, account number, meter identifiers and raw source evidence are not included. The request uses the Responses API with `store: false`. The app does not log or save the advice.

Set `OPENAI_API_KEY` in the project `.env` and restart the app; `OPENAI_MODEL` is optional. The model gives possible explanations and a practical suggestion, not proof of a cause or a guaranteed saving. Synthetic readings and injected events are labeled as tests. The latest three complete days can be compared with the previous four when a continuous real hourly series supports it; a bill comparison is not independent historical data when the periods overlap. If there is insufficient history, the answer should say so. Model output can still be wrong; check the underlying readings and bill.

## Interface styling

The interface uses Pico CSS 2.1.1, bundled locally at `static/vendor/pico.min.css` with its MIT license in the same folder. It does not require a CDN at runtime. `static/app.css` contains the small set of app-specific layout rules. Restart the local server after updates so it serves the stylesheet routes.
