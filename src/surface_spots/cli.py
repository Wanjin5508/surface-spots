"""Command-line interface for surface-spots."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .detection import DetectionConfig, detect_spots
from .io import SurfaceFormatError, read_surface_txt


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="surface-spots",
        description="Extract the brightest Z pixel from every spot in an X/Y/Z surface scan.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input", type=Path, help="Scanner TXT file")
    parser.add_argument("-o", "--output-dir", type=Path, default=Path.cwd(), help="Output directory")
    parser.add_argument("--prefix", help="Output filename prefix (default: input filename stem)")
    parser.add_argument("--background-sigma", type=float, default=35.0, help="Local-background Gaussian sigma in pixels")
    parser.add_argument("--threshold-k", type=float, default=1.8, help="Candidate threshold in robust standard deviations")
    parser.add_argument("--threshold", type=float, help="Manual residual threshold; overrides --threshold-k")
    parser.add_argument("--min-area", type=int, default=9, help="Minimum candidate area in pixels")
    parser.add_argument("--marker-sigma", type=float, default=4.0, help="Smoothing sigma used only to find watershed markers")
    parser.add_argument("--marker-prominence", type=float, help="Minimum marker prominence in Z units (automatic if omitted)")
    parser.add_argument("--marker-prominence-factor", type=float, default=0.65, help="Automatic prominence as a multiple of robust residual sigma")
    parser.add_argument("--bins", type=int, default=20, help="Histogram bin count")
    parser.add_argument("--histogram-value", choices=("corrected", "raw"), default="corrected", help="Quantity plotted in the histogram")
    parser.add_argument("--dpi", type=int, default=180, help="Plot resolution")
    parser.add_argument("--no-overlay", action="store_true", help="Do not create the detection overlay PNG")
    return parser


def run(args: argparse.Namespace) -> list[Path]:
    from .outputs import write_detection_overlay, write_histogram, write_peaks_csv

    surface = read_surface_txt(args.input)
    config = DetectionConfig(
        background_sigma=args.background_sigma,
        threshold_k=args.threshold_k,
        threshold=args.threshold,
        min_area=args.min_area,
        marker_sigma=args.marker_sigma,
        marker_prominence=args.marker_prominence,
        marker_prominence_factor=args.marker_prominence_factor,
    )
    result = detect_spots(surface, config)
    if not result.peaks:
        raise ValueError("No bright spots were detected; lower the threshold or min-area setting")

    prefix = args.prefix or args.input.stem
    output_dir = args.output_dir.expanduser().resolve()
    csv_path = write_peaks_csv(output_dir / f"{prefix}_peaks.csv", surface, result)
    histogram_path = write_histogram(
        output_dir / f"{prefix}_histogram.png",
        surface,
        result,
        bins=args.bins,
        value=args.histogram_value,
        dpi=args.dpi,
    )
    paths = [csv_path, histogram_path]
    if not args.no_overlay:
        paths.append(
            write_detection_overlay(
                output_dir / f"{prefix}_detections.png", surface, result, dpi=args.dpi
            )
        )

    print(f"Input: {surface.path}")
    print(f"Grid: {surface.shape[1]} x {surface.shape[0]}")
    print(f"Residual threshold: {result.threshold:.6g} {surface.z_unit}")
    print(f"Marker prominence: {result.marker_prominence:.6g} {surface.z_unit}")
    print(f"Detected spots: {len(result.peaks)}")
    for path in paths:
        print(f"Wrote: {path}")
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        run(args)
    except (FileNotFoundError, SurfaceFormatError, ValueError) as exc:
        print(f"surface-spots: error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
