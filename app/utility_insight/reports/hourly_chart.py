"""Draw seven daily panels with hourly detail, as an SVG with hover labels.

The SVG is written by hand because Matplotlib cannot add hover labels.
"""

from dataclasses import dataclass
from datetime import date, datetime
from html import escape
from pathlib import Path

from utility_insight.core.errors import InsightError
from utility_insight.core.models import ELECTRICITY, SIMULATED, WATER, Reading
from utility_insight.core.parsing import parse_hour
from utility_insight.reports.chart_data import ChartData, load_chart_data

TEMPERATURE = "temperature"
TITLES = {
    ELECTRICITY: "Electricity kWh/hour",
    WATER: "Water m³/hour",
    TEMPERATURE: "Outdoor temperature °C",
}
BASELINE_COLORS = {ELECTRICITY: "#F59E0B", WATER: "#0EA5E9"}
TEST_COLORS = {ELECTRICITY: "#D97706", WATER: "#0284C7"}
WEATHER_COLOR = NIGHT_COLOR = "#6366F1"
EVENT_COLOR = "#DC2626"

DAYS = 7
WIDTH = 1900
DAY_HEIGHT = 630
HEADER_HEIGHT = 100
LEFT = 115
PLOT_WIDTH = 1690
HOUR_WIDTH = PLOT_WIDTH / 23
PANEL_SPACING = 188
PANEL_HEIGHT = 138
GRID_HEIGHT = PANEL_HEIGHT - 5
GRID_ROWS = 4


@dataclass
class _Point:
    time: datetime
    value: float
    event: str = ""


@dataclass
class _Series:
    label: str
    color: str
    points: list[_Point]


def draw_hourly_chart(
    test_path: Path, output: Path, baseline_path: Path, weather_path: Path
) -> None:
    """Draw the chart without changing the input files."""
    data = load_chart_data(test_path, baseline_path, weather_path)
    if any(row.source != SIMULATED for row in data.test + data.baseline):
        raise InsightError("Detailed scenario chart requires simulated readings.")
    days = sorted({moment.date() for moment in data.times})
    if len(days) != DAYS:
        raise InsightError("Detailed chart requires seven calendar days.")

    parts = [_header()]
    for index, day in enumerate(days):
        top = HEADER_HEIGHT - 5 + index * DAY_HEIGHT
        parts.append(_text(55, top, day.isoformat(), size=20, bold=True))
        for row, key in enumerate(TITLES):
            parts += _draw_panel(top + 23 + row * PANEL_SPACING, key, _series_for(data, key, day))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("".join(parts) + "</svg>", encoding="utf-8")


def _series_for(data: ChartData, key: str, day: date) -> list[_Series]:
    if key == TEMPERATURE:
        points = [
            _Point(moment, data.weather[moment])
            for moment in data.times
            if moment.date() == day and moment in data.weather
        ]
        return [_Series("Weather", WEATHER_COLOR, points)]
    return [
        _Series("Baseline", BASELINE_COLORS[key], _points(data.baseline, key, day)),
        _Series("Test", TEST_COLORS[key], _points(data.test, key, day)),
    ]


def _points(readings: list[Reading], utility: str, day: date) -> list[_Point]:
    points = [
        _Point(parse_hour(row.timestamp), float(row.value), row.event)
        for row in readings
        if row.utility == utility and parse_hour(row.timestamp).date() == day
    ]
    return sorted(points, key=lambda point: point.time)


def _draw_panel(top: int, key: str, series: list[_Series]) -> list[str]:
    parts = [_text(LEFT, top - 4, TITLES[key], size=12, bold=True)]
    values = [point.value for line in series for point in line.points]
    if not values:
        return [*parts, _text(LEFT, top + 60, "Unavailable", size=12)]

    low, high = _value_range(key, values)
    parts += _draw_grid(top, low, high)
    for line in series:
        if line.points:
            parts += _draw_series(top, line, low, high)
    return parts


def _value_range(key: str, values: list[float]) -> tuple[float, float]:
    if key == TEMPERATURE:
        return min(values) - 1, max(values) + 1
    low, high = min(0.0, *values), max(values)
    return low, high if high > low else low + 1


def _draw_grid(top: int, low: float, high: float) -> list[str]:
    bottom = top + PANEL_HEIGHT
    parts = [
        f'<rect x="{LEFT + HOUR_WIDTH:.1f}" y="{top + 5}" width="{4 * HOUR_WIDTH:.1f}" '
        f'height="{GRID_HEIGHT}" fill="{NIGHT_COLOR}" fill-opacity="0.07"/>'
    ]
    for hour in range(24):
        x = LEFT + hour * HOUR_WIDTH
        color = "#bac8ce" if hour % 6 == 0 else "#e3e9eb"
        parts.append(
            f'<line x1="{x:.1f}" y1="{top + 5}" x2="{x:.1f}" y2="{bottom}" stroke="{color}"/>'
        )
        parts.append(_text(x, bottom + 18, f"{hour:02d}", size=12, anchor="middle"))
    for row in range(GRID_ROWS + 1):
        y = bottom - GRID_HEIGHT * row / GRID_ROWS
        value = low + (high - low) * row / GRID_ROWS
        parts.append(
            f'<line x1="{LEFT}" y1="{y:.1f}" x2="{LEFT + PLOT_WIDTH}" y2="{y:.1f}" '
            'stroke="#d4dfe1"/>'
        )
        parts.append(_text(LEFT - 8, y + 4, f"{value:.2f}", size=11, anchor="end"))
    return parts


def _draw_series(top: int, line: _Series, low: float, high: float) -> list[str]:
    def position(point: _Point) -> tuple[float, float]:
        x = LEFT + point.time.hour * HOUR_WIDTH
        y = top + PANEL_HEIGHT - GRID_HEIGHT * (point.value - low) / (high - low)
        return x, y

    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in map(position, line.points))
    dashes = ' stroke-dasharray="6 4"' if line.label == "Baseline" else ""
    parts = [
        f'<polyline points="{path}" fill="none" stroke="{line.color}" stroke-width="2.3"{dashes}/>'
    ]
    for point in line.points:
        x, y = position(point)
        color = EVENT_COLOR if point.event else line.color
        hover = f"{line.label} {point.time.isoformat()}: {point.value:.6f} {point.event}"
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}">'
            f"<title>{escape(hover)}</title></circle>"
        )
    return parts


def _header() -> str:
    height = HEADER_HEIGHT + DAYS * DAY_HEIGHT
    title = "SIMULATED: detailed hourly baseline and scenario"
    subtitle = (
        "24 hourly grid columns per day · light dashed line: baseline · dark line: simulated test "
        "· red points: injected events · purple: outdoor temperature "
        "· hover on points for exact values"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}"><rect width="100%" height="100%" fill="white"/>'
        + _text(55, 35, title, size=24, bold=True)
        + _text(55, 60, subtitle, size=15)
    )


def _text(
    x: float, y: float, content: str, *, size: int, bold: bool = False, anchor: str = "start"
) -> str:
    weight = ' font-weight="bold"' if bold else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-family="sans-serif" font-size="{size}"{weight} '
        f'text-anchor="{anchor}">{escape(content)}</text>'
    )
