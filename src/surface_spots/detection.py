"""Background correction and marker-controlled bright-spot segmentation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import gaussian_filter, label as ndi_label
from skimage.measure import label as sk_label
from skimage.morphology import h_maxima
from skimage.segmentation import watershed

from .io import SurfaceMap


@dataclass(frozen=True)
class DetectionConfig:
    """Parameters controlling background correction and spot separation."""

    background_sigma: float = 35.0
    threshold_k: float = 1.8
    threshold: float | None = None
    min_area: int = 9
    marker_sigma: float = 4.0
    marker_prominence: float | None = None
    marker_prominence_factor: float = 0.65

    def validate(self) -> None:
        if self.background_sigma <= 0:
            raise ValueError("background_sigma must be greater than zero")
        if self.threshold_k < 0:
            raise ValueError("threshold_k cannot be negative")
        if self.min_area < 1:
            raise ValueError("min_area must be at least one")
        if self.marker_sigma < 0:
            raise ValueError("marker_sigma cannot be negative")
        if self.marker_prominence is not None and self.marker_prominence <= 0:
            raise ValueError("marker_prominence must be greater than zero")
        if self.marker_prominence_factor <= 0:
            raise ValueError("marker_prominence_factor must be greater than zero")


@dataclass(frozen=True)
class Peak:
    spot_id: int
    peak_x: float
    peak_y: float
    peak_row: int
    peak_col: int
    peak_z_raw: float
    local_background_z: float
    peak_height: float
    peak_residual: float
    area_pixels: int


@dataclass(frozen=True)
class DetectionResult:
    peaks: tuple[Peak, ...]
    background: NDArray[np.float64]
    residual: NDArray[np.float64]
    candidate_mask: NDArray[np.bool_]
    labels: NDArray[np.int32]
    threshold: float
    robust_sigma: float
    marker_prominence: float


def _robust_location_scale(values: NDArray[np.float64]) -> tuple[float, float]:
    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median)))
    scale = 1.4826 * mad
    if scale == 0.0:
        scale = float(np.std(values))
    return median, scale


def _remove_small_components(mask: NDArray[np.bool_], min_area: int) -> NDArray[np.bool_]:
    components, count = ndi_label(mask, structure=np.ones((3, 3), dtype=np.uint8))
    if count == 0:
        return np.zeros_like(mask)
    areas = np.bincount(components.ravel())
    keep = areas >= min_area
    keep[0] = False
    return keep[components]


def _ensure_component_markers(
    markers: NDArray[np.int32],
    mask: NDArray[np.bool_],
    marker_surface: NDArray[np.float64],
) -> NDArray[np.int32]:
    """Guarantee that smoothing did not erase the only marker in a weak spot."""

    components = sk_label(mask, connectivity=2)
    next_marker = int(markers.max()) + 1
    for component_id in range(1, int(components.max()) + 1):
        component = components == component_id
        if np.any(markers[component]):
            continue
        coords = np.argwhere(component)
        values = marker_surface[component]
        row, col = coords[int(np.argmax(values))]
        markers[row, col] = next_marker
        next_marker += 1
    return markers


def detect_spots(surface: SurfaceMap, config: DetectionConfig | None = None) -> DetectionResult:
    """Detect spots and return the brightest original pixel in each one.

    A broad Gaussian estimates the scanner baseline. Candidate foreground is
    thresholded on the background-subtracted map. H-maxima supply distinct
    markers for nearby peaks, and watershed separates candidate regions that
    touch at the threshold level.
    """

    config = config or DetectionConfig()
    config.validate()
    z = np.asarray(surface.z, dtype=np.float64)

    background = gaussian_filter(z, sigma=config.background_sigma, mode="reflect")
    residual = z - background
    median, robust_sigma = _robust_location_scale(residual)
    used_threshold = (
        float(config.threshold)
        if config.threshold is not None
        else median + config.threshold_k * robust_sigma
    )
    candidate_mask = _remove_small_components(residual > used_threshold, config.min_area)
    if not np.any(candidate_mask):
        return DetectionResult(
            peaks=(),
            background=background,
            residual=residual,
            candidate_mask=candidate_mask,
            labels=np.zeros(z.shape, dtype=np.int32),
            threshold=used_threshold,
            robust_sigma=robust_sigma,
            marker_prominence=0.0,
        )

    marker_surface = (
        gaussian_filter(residual, sigma=config.marker_sigma, mode="reflect")
        if config.marker_sigma > 0
        else residual
    )
    prominence = (
        float(config.marker_prominence)
        if config.marker_prominence is not None
        else max(config.marker_prominence_factor * robust_sigma, np.finfo(float).eps)
    )
    marker_mask = h_maxima(marker_surface, prominence) & candidate_mask
    markers = sk_label(marker_mask, connectivity=2).astype(np.int32, copy=False)
    markers = _ensure_component_markers(markers, candidate_mask, marker_surface)

    raw_labels = watershed(
        -marker_surface,
        markers=markers,
        mask=candidate_mask,
        connectivity=np.ones((3, 3), dtype=np.uint8),
    ).astype(np.int32, copy=False)

    unsorted: list[tuple[int, Peak]] = []
    for old_id in range(1, int(raw_labels.max()) + 1):
        coords = np.argwhere(raw_labels == old_id)
        if len(coords) == 0:
            continue
        raw_values = z[coords[:, 0], coords[:, 1]]
        row, col = coords[int(np.argmax(raw_values))]
        unsorted.append(
            (
                old_id,
                Peak(
                    spot_id=0,
                    peak_x=float(surface.x[col]),
                    peak_y=float(surface.y[row]),
                    peak_row=int(row),
                    peak_col=int(col),
                    peak_z_raw=float(z[row, col]),
                    local_background_z=float(background[row, col]),
                    peak_height=float(z[row, col] - background[row, col]),
                    peak_residual=float(residual[row, col]),
                    area_pixels=int(len(coords)),
                ),
            )
        )

    unsorted.sort(key=lambda item: (item[1].peak_row, item[1].peak_col))
    labels = np.zeros_like(raw_labels, dtype=np.int32)
    peaks: list[Peak] = []
    for new_id, (old_id, peak) in enumerate(unsorted, start=1):
        labels[raw_labels == old_id] = new_id
        peaks.append(
            Peak(
                spot_id=new_id,
                peak_x=peak.peak_x,
                peak_y=peak.peak_y,
                peak_row=peak.peak_row,
                peak_col=peak.peak_col,
                peak_z_raw=peak.peak_z_raw,
                local_background_z=peak.local_background_z,
                peak_height=peak.peak_height,
                peak_residual=peak.peak_residual,
                area_pixels=peak.area_pixels,
            )
        )

    return DetectionResult(
        peaks=tuple(peaks),
        background=background,
        residual=residual,
        candidate_mask=candidate_mask,
        labels=labels,
        threshold=used_threshold,
        robust_sigma=robust_sigma,
        marker_prominence=prominence,
    )

