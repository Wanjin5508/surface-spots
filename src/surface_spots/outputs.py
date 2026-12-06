"""CSV and plot writers for bright-spot results."""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .detection import DetectionResult
from .io import SurfaceMap


def write_peaks_csv(path: str | Path, surface: SurfaceMap, result: DetectionResult) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "spot_id",
        "peak_x",
        "peak_y",
        "peak_row",
        "peak_col",
        "peak_z_raw",
        "local_background_z",
        "peak_height",
        "peak_residual",
        "area_pixels",
        "x_unit",
        "y_unit",
        "z_unit",
    ]
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for peak in result.peaks:
            writer.writerow(
                {
                    "spot_id": peak.spot_id,
                    "peak_x": f"{peak.peak_x:.9g}",
                    "peak_y": f"{peak.peak_y:.9g}",
                    "peak_row": peak.peak_row,
                    "peak_col": peak.peak_col,
                    "peak_z_raw": f"{peak.peak_z_raw:.12g}",
                    "local_background_z": f"{peak.local_background_z:.12g}",
                    "peak_height": f"{peak.peak_height:.12g}",
                    "peak_residual": f"{peak.peak_residual:.12g}",
                    "area_pixels": peak.area_pixels,
                    "x_unit": surface.x_unit,
                    "y_unit": surface.y_unit,
                    "z_unit": surface.z_unit,
                }
            )
    return output


def write_histogram(
    path: str | Path,
    surface: SurfaceMap,
    result: DetectionResult,
    *,
    bins: int = 20,
    value: str = "corrected",
    dpi: int = 180,
) -> Path:
    if not result.peaks:
        raise ValueError("Cannot plot a histogram because no spots were detected")
    if value not in {"corrected", "raw"}:
        raise ValueError("Histogram value must be 'corrected' or 'raw'")

    if value == "corrected":
        values = [peak.peak_height for peak in result.peaks]
        xlabel = f"Peak height above local background / {surface.z_unit}"
    else:
        values = [peak.peak_z_raw for peak in result.peaks]
        xlabel = f"Raw peak Z / {surface.z_unit}"

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 5), constrained_layout=True)
    ax.hist(values, bins=bins, color="#277da1", edgecolor="white", linewidth=0.8)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Count")
    ax.set_title(f"Bright-spot peak distribution (n={len(values)})")
    ax.grid(axis="y", alpha=0.2)
    fig.savefig(output, dpi=dpi)
    plt.close(fig)
    return output


def write_detection_overlay(
    path: str | Path,
    surface: SurfaceMap,
    result: DetectionResult,
    *,
    dpi: int = 180,
) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 7), constrained_layout=True)
    image = ax.imshow(surface.z, origin="lower", aspect="equal", cmap="viridis")
    fig.colorbar(image, ax=ax, label=f"Z / {surface.z_unit}")
    if result.peaks:
        ax.scatter(
            [peak.peak_col for peak in result.peaks],
            [peak.peak_row for peak in result.peaks],
            s=28,
            marker="x",
            color="red",
            linewidths=1.0,
        )
    ax.set_xlabel("X index")
    ax.set_ylabel("Y index")
    ax.set_title(f"Detected bright-spot peaks (n={len(result.peaks)})")
    fig.savefig(output, dpi=dpi)
    plt.close(fig)
    return output

