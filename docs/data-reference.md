# Data reference

## Meter readings CSV

| Column | Values |
|---|---|
| `timestamp` | ISO 8601, on the hour, with a UTC offset |
| `utility` | `electricity` or `water` |
| `value` | Zero or more |
| `unit` | `kWh` or `Wh`; `m3`, `m³` or `L` |
| `kind` | `interval` (use during the hour that starts then) or `cumulative` (the meter's value then) |

```csv
timestamp,utility,value,unit,kind
2025-01-01T00:00:00+04:00,electricity,1.2,kWh,interval
2025-01-01T00:00:00+04:00,water,50,L,interval
```

Simulated files add `source` and `event`. Keep both when editing, so the data stays labelled as simulated.

## Simulation

Each utility gets `bill consumption × 7 ÷ bill days`, spread over 168 hours. A scenario is added on top:

| Scenario | Effect |
|---|---|
| `night_water_leak` | More water at 01:00–05:00 on the last three nights |
| `night_elec_increase` | More electricity at the same times |
| `both` | Both of the above |
| `temperature_increase` | More electricity in hours above 24°C, on the last three days |
| `party_spike` | More of both at 18:00–24:00 on day six |

To run one without the app, see `uv run playground/simulate_scenarios.py --help`. After editing a CSV, redraw its charts with `playground/plot_readings.py`.

## Rules

- **Night-time alert:** each of the last three nights (01:00–05:00) is more than 50% above the average of at least four earlier nights.
- **Weather comparison:** the latest day against at least seven earlier days within 2°C. A simulated week is too short for this.

## Tariffs

`data/reference/taqa_tariffs.json` is **not yet used by the app**. Most rates come from TAQA's 2017 booklet, which says they change yearly. Its `metadata` records sources and open questions. Confirm a rate, and whether it includes VAT, before using it.
