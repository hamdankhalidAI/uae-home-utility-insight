"""Simulate a week from the command line, without starting the app.

Run `uv run playground/simulate_scenarios.py --help` for the options.
"""

import argparse
import shutil
from pathlib import Path

from utility_insight.core.simulation import SCENARIOS, simulate_week
from utility_insight.reports.hourly_chart import draw_hourly_chart
from utility_insight.reports.overview_chart import draw_overview
from utility_insight.services.reading_files import read_weather, write_readings


def run(args: argparse.Namespace) -> None:
    weather = read_weather(args.weather)

    def simulate(scenario: str) -> list:
        return simulate_week(
            args.end, args.days, args.electricity, args.water, scenario, weather, args.garden
        )

    # Simulate first, so that invalid options do not leave an empty folder.
    baseline, test = simulate("none"), simulate(args.scenario)
    folder: Path = args.output_dir
    folder.mkdir(parents=True)
    files = {
        name: folder / f"{name}.csv" for name in ("baseline", "simulated_tests", "temperature")
    }
    write_readings(files["baseline"], baseline)
    write_readings(files["simulated_tests"], test)
    shutil.copyfile(args.weather, files["temperature"])
    sources = (files["baseline"], files["temperature"])
    draw_overview(files["simulated_tests"], folder / "overview.svg", *sources)
    draw_hourly_chart(files["simulated_tests"], folder / "hourly_grids.svg", *sources)
    print("Created", folder)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end", required=True, help="bill end: ISO 8601 midnight with offset")
    parser.add_argument("--days", required=True, help="days in the bill period")
    parser.add_argument("--electricity", default="", help="kWh on the bill")
    parser.add_argument("--water", default="", help="m³ on the bill")
    parser.add_argument(
        "--weather", required=True, type=Path, help="CSV with timestamp and temperature_c"
    )
    parser.add_argument("--scenario", choices=SCENARIOS, default="none")
    parser.add_argument("--output-dir", required=True, type=Path, help="a new folder")
    parser.add_argument("--no-garden", dest="garden", action="store_false")
    return parser.parse_args()


if __name__ == "__main__":
    run(parse_args())
