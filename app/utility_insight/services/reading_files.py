"""Save generated readings as CSV files."""

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from utility_insight.core.models import ELECTRICITY, Reading


@dataclass(frozen=True)
class PrototypeFiles:
    """The set of files produced by one simulation."""

    baseline: Path
    test: Path
    weather: Path
    overview: Path
    hourly: Path

    @property
    def report(self) -> Path:
        """The high-resolution image saved next to the overview."""
        return self.overview.with_suffix(".png")

    def all(self) -> list[Path]:
        return [self.baseline, self.test, self.weather, self.overview, self.hourly, self.report]


def next_prototype_files(folder: Path) -> PrototypeFiles:
    """Choose names that do not exist yet, so user edits are never overwritten."""
    folder.mkdir(parents=True, exist_ok=True)
    number = 0
    while True:
        suffix = f"_{number}" if number else ""
        files = PrototypeFiles(
            baseline=folder / f"prototype_readings{suffix}.csv",
            test=folder / f"simulated_tests{suffix}.csv",
            weather=folder / f"temperature{suffix}.csv",
            overview=folder / f"simulation{suffix}.svg",
            hourly=folder / f"simulation{suffix}_detailed.svg",
        )
        if not any(path.exists() for path in files.all()):
            return files
        number += 1


def write_readings(path: Path, readings: list[Reading]) -> None:
    """Write readings to a new file. Mode "x" refuses to replace an existing one."""
    with path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["timestamp", "utility", "value", "unit", "kind", "source", "event"])
        for row in readings:
            unit = "kWh" if row.utility == ELECTRICITY else "m3"
            writer.writerow(
                [row.timestamp, row.utility, row.value, unit, "interval", row.source, row.event]
            )


def write_weather(path: Path, hourly: list[dict[str, Any]]) -> None:
    """Write hourly temperatures to a new file."""
    with path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["timestamp", "temperature_c"])
        writer.writeheader()
        writer.writerows(hourly)


def read_weather(path: Path) -> dict[str, float]:
    """Read temperatures, skipping hours with no value."""
    with path.open(encoding="utf-8", newline="") as file:
        return {
            row["timestamp"]: float(row["temperature_c"])
            for row in csv.DictReader(file)
            if row["temperature_c"] != ""
        }
