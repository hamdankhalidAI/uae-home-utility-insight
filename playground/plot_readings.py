"""Redraw the charts after editing a simulated CSV.

Example: uv run playground/plot_readings.py outbox/simulated_tests.csv \\
    --baseline outbox/prototype_readings.csv --weather outbox/temperature.csv
"""

import argparse
from pathlib import Path

from utility_insight.reports.hourly_chart import draw_hourly_chart
from utility_insight.reports.overview_chart import draw_overview


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--weather", type=Path)
    parser.add_argument("--output", type=Path, default=Path("outbox/simulation.svg"))
    parser.add_argument("--detailed-output", type=Path)
    args = parser.parse_args()
    if args.detailed_output and not (args.baseline and args.weather):
        parser.error("--detailed-output requires --baseline and --weather")

    draw_overview(args.csv, args.output, args.baseline, args.weather)
    print("Wrote", args.output)
    if args.detailed_output:
        draw_hourly_chart(args.csv, args.detailed_output, args.baseline, args.weather)
        print("Wrote", args.detailed_output)


if __name__ == "__main__":
    main()
