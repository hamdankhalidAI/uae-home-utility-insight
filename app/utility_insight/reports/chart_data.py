"""Load the files that the charts are drawn from."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from utility_insight.core.models import Reading
from utility_insight.core.parsing import parse_hour
from utility_insight.core.readings import load_csv
from utility_insight.services.reading_files import read_weather


@dataclass
class ChartData:
    test: list[Reading]
    baseline: list[Reading]
    weather: dict[datetime, float]
    has_issues: bool

    @property
    def times(self) -> list[datetime]:
        return sorted({parse_hour(row.timestamp) for row in self.test})


def load_chart_data(
    test_path: Path, baseline_path: Path | None = None, weather_path: Path | None = None
) -> ChartData:
    test, issues = load_csv(test_path.read_text(encoding="utf-8"))
    baseline: list[Reading] = []
    if baseline_path:
        baseline, baseline_issues = load_csv(baseline_path.read_text(encoding="utf-8"))
        issues += baseline_issues
    temperatures = read_weather(weather_path) if weather_path else {}
    weather = {parse_hour(stamp): value for stamp, value in temperatures.items()}
    return ChartData(test, baseline, weather, bool(issues))
