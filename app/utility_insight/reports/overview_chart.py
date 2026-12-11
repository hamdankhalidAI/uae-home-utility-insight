"""Draw a one-page overview of a simulated week, as SVG and 300-dpi PNG."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any

import matplotlib
from matplotlib.axes import Axes
from matplotlib.dates import DateFormatter, DayLocator
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch

from utility_insight.core.errors import InsightError
from utility_insight.core.models import ELECTRICITY, UNITS, WATER, Reading
from utility_insight.core.parsing import parse_hour, parse_number
from utility_insight.core.readings import ONE_HOUR, total
from utility_insight.core.simulation import EVENTS
from utility_insight.reports.chart_data import ChartData, load_chart_data

# Keep SVG text as text, so it can be searched and read by screen readers.
matplotlib.rcParams["svg.fonttype"] = "none"

INK, BODY, MUTED, FAINT = "#0F172A", "#475569", "#64748B", "#94A3B8"
PAGE, CARD, BORDER, AXIS = "#F8FAFC", "#FFFFFF", "#E2E8F0", "#CBD5E1"
ANOMALY, ANOMALY_TEXT, NIGHT, WARNING = "#DC2626", "#B91C1C", "#6366F1", "#9A3412"
TEMPERATURE = "temperature"
DPI = 300
MAX_ANNOTATIONS = 2


@dataclass(frozen=True)
class _Panel:
    key: str
    title: str
    unit: str
    color: str
    baseline_color: str


PANELS = (
    _Panel(ELECTRICITY, "Electricity", "kWh / hour", "#D97706", "#F59E0B"),
    _Panel(WATER, "Water", "m³ / hour", "#0284C7", "#0EA5E9"),
    _Panel(TEMPERATURE, "Outdoor temperature", "°C", "#6366F1", "#6366F1"),
)


def draw_overview(
    test_path: Path,
    output: Path,
    baseline_path: Path | None = None,
    weather_path: Path | None = None,
) -> None:
    """Draw the chart without changing the input files."""
    data = load_chart_data(test_path, baseline_path, weather_path)
    times = data.times
    if len(times) < 2:
        raise InsightError("At least two hourly readings are required to plot.")
    first, last = times[0], times[-1]
    data.weather = {t: value for t, value in data.weather.items() if first <= t <= last}

    figure = Figure(figsize=(15, 10.8), facecolor=PAGE)
    _draw_header(figure, data, times)
    _draw_tiles(figure, data)
    for index, panel in enumerate(PANELS):
        _draw_panel(figure, index, panel, data, first, last)
    _draw_footer(figure, data)

    output.parent.mkdir(parents=True, exist_ok=True)
    for path in dict.fromkeys((output, output.with_suffix(".png"))):
        figure.savefig(path, dpi=DPI, bbox_inches="tight", pad_inches=0.25, facecolor=PAGE)


def _draw_header(figure: Figure, data: ChartData, times: list[datetime]) -> None:
    period = f"{times[0]:%d %b %Y} – {times[-1]:%d %b %Y}"
    details = "Location not supplied  ·  Tariff not confirmed"
    lines: list[tuple[float, str, dict[str, Any]]] = [
        (
            0.956,
            "HOME UTILITY INSIGHT  /  SIMULATION REPORT",
            {"color": MUTED, "fontsize": 9, "fontweight": "bold"},
        ),
        (
            0.916,
            "A clearer view of home energy",
            {"color": INK, "fontsize": 24, "fontweight": "bold"},
        ),
        (
            0.885,
            f"{period}  ·  {len(times)} hourly intervals  ·  {details}",
            {"color": BODY, "fontsize": 9.5},
        ),
        (
            0.862,
            "Synthetic test readings • Weather is historical reanalysis, "
            "not evidence of household use",
            {"color": MUTED, "fontsize": 9},
        ),
    ]
    for y, text, style in lines:
        figure.text(0.065, y, text, **style)


def _draw_tiles(figure: Figure, data: ChartData) -> None:
    peak = f"{max(data.weather.values()):.1f} °C" if data.weather else "Not available"
    tiles = {
        "ELECTRICITY": _total_label(data.test, ELECTRICITY),
        "WATER": _total_label(data.test, WATER),
        "PEAK OUTDOOR TEMP": peak,
        "ESTIMATED COST": "Not provided",
    }
    for index, (title, value) in enumerate(tiles.items()):
        x = 0.065 + index * 0.222
        card = FancyBboxPatch(
            (x, 0.775),
            0.208,
            0.065,
            boxstyle="round,pad=0.008,rounding_size=0.008",
            transform=figure.transFigure,
            facecolor=CARD,
            edgecolor=BORDER,
            linewidth=0.8,
        )
        figure.add_artist(card)
        figure.text(x + 0.012, 0.816, title, color=MUTED, fontsize=8, fontweight="bold")
        figure.text(x + 0.012, 0.785, value, color=INK, fontsize=14, fontweight="bold")


def _total_label(readings: list[Reading], utility: str) -> str:
    rows = [row for row in readings if row.utility == utility]
    return f"{total(rows):,.2f} {UNITS[utility]}" if rows else "Not available"


def _draw_panel(
    figure: Figure, index: int, panel: _Panel, data: ChartData, first: datetime, last: datetime
) -> None:
    axes = figure.add_axes((0.075, 0.56 - index * 0.225, 0.79, 0.16), facecolor=CARD)
    _style_axes(axes, panel, first, last)
    _shade_nights(axes, first, last)
    if panel.key == TEMPERATURE:
        handles = _plot_weather(axes, panel, data)
    else:
        handles = _plot_usage(axes, panel, data)
    if handles:
        axes.legend(
            handles=handles,
            loc="upper right",
            bbox_to_anchor=(1, 1.24),
            frameon=False,
            ncol=3,
            fontsize=7.5,
            handlelength=1.8,
            columnspacing=1.2,
        )
    else:
        axes.text(
            0.5,
            0.5,
            "Not available",
            ha="center",
            va="center",
            transform=axes.transAxes,
            color=FAINT,
            fontsize=10,
        )
    axes.set_xlim(first, last)


def _style_axes(axes: Axes, panel: _Panel, first: datetime, last: datetime) -> None:
    axes.spines[["top", "right"]].set_visible(False)
    axes.spines[["bottom", "left"]].set_color(AXIS)
    axes.set_axisbelow(True)
    axes.grid(axis="y", color=FAINT, alpha=0.45, linestyle="--", linewidth=0.65)
    axes.tick_params(axis="both", colors=BODY, labelsize=8, length=0, pad=6)
    axes.set_ylabel(panel.unit, color=BODY, fontsize=9, labelpad=10)
    axes.set_title(panel.title, loc="left", color=INK, fontsize=12, fontweight="bold", pad=18)
    axes.xaxis.set_major_locator(DayLocator(tz=first.tzinfo))
    axes.xaxis.set_major_formatter(DateFormatter("%d %b", tz=first.tzinfo))


def _shade_nights(axes: Axes, first: datetime, last: datetime) -> None:
    for offset in range((last.date() - first.date()).days + 1):
        day = first.date() + timedelta(days=offset)
        start = datetime.combine(day, time(1), tzinfo=first.tzinfo)
        axes.axvspan(start, start + timedelta(hours=4), color=NIGHT, alpha=0.07, lw=0)


def _plot_weather(axes: Axes, panel: _Panel, data: ChartData) -> list[Line2D]:
    if not data.weather:
        return []
    times = sorted(data.weather)
    axes.plot(times, [data.weather[t] for t in times], color=panel.color, lw=1.8)
    return [Line2D([0], [0], color=panel.color, lw=1.8, label=panel.title)]


def _plot_usage(axes: Axes, panel: _Panel, data: ChartData) -> list[Line2D]:
    handles = []
    series = (
        (data.baseline, "--", panel.baseline_color, 0.8, "Baseline"),
        (data.test, "-", panel.color, 1.0, "Simulated test"),
    )
    for readings, style, color, alpha, label in series:
        rows = [row for row in readings if row.utility == panel.key]
        if not rows:
            continue
        times, values = _with_breaks(rows)
        axes.plot(times, values, style, color=color, lw=1.7, alpha=alpha)
        handles.append(Line2D([0], [0], color=color, lw=1.7, linestyle=style, label=label))

    events = [row for row in data.test if row.utility == panel.key and row.event]
    if events:
        _mark_events(axes, events)
        handles.append(
            Line2D(
                [0],
                [0],
                marker="o",
                linestyle="",
                color=ANOMALY,
                markersize=4,
                label="Injected anomaly",
            )
        )
    return handles


def _with_breaks(rows: list[Reading]) -> tuple[list[datetime], list[float]]:
    """Return plot points, with a visible break wherever an hour is missing."""
    times: list[datetime] = []
    values: list[float] = []
    for row in sorted(rows, key=lambda row: parse_hour(row.timestamp)):
        moment = parse_hour(row.timestamp)
        if times and moment - times[-1] > ONE_HOUR:
            times.append(moment)
            values.append(float("nan"))
        times.append(moment)
        values.append(float(row.value))
    return times, values


def _mark_events(axes: Axes, events: list[Reading]) -> None:
    axes.scatter(
        [parse_hour(row.timestamp) for row in events],
        [float(row.value) for row in events],
        color=ANOMALY,
        s=12,
        zorder=5,
    )
    # Label the peak of each kind of event, in the margin and clear of the data.
    peaks: dict[str, Reading] = {}
    for row in events:
        name = row.event if row.event in EVENTS else "marked event"
        if name not in peaks or parse_number(row.value, name) > parse_number(
            peaks[name].value, name
        ):
            peaks[name] = row
    for index, (name, row) in enumerate(list(peaks.items())[:MAX_ANNOTATIONS]):
        axes.annotate(
            f"{name.replace('_', ' ').title()}\n(simulated)",
            xy=(parse_hour(row.timestamp), float(row.value)),
            xytext=(1.025, 0.77 - index * 0.35),
            textcoords="axes fraction",
            ha="left",
            va="center",
            fontsize=7.5,
            color=ANOMALY_TEXT,
            arrowprops={"arrowstyle": "-", "color": ANOMALY, "lw": 0.7},
            annotation_clip=False,
        )


def _draw_footer(figure: Figure, data: ChartData) -> None:
    note = (
        "01:00–05:00 shaded  ·  Figures are illustrative; "
        "no appliance fault, leak, or actual event is inferred."
    )
    figure.text(0.075, 0.045, note, fontsize=8, color=MUTED)
    if data.has_issues:
        warning = "Missing intervals are shown as breaks; review the source data."
        figure.text(0.075, 0.027, warning, fontsize=8, color=WARNING)
