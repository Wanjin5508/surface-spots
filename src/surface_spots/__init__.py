"""Bright-spot detection for scanned material surface maps."""

from .detection import DetectionConfig, DetectionResult, Peak, detect_spots
from .io import SurfaceFormatError, SurfaceMap, read_surface_txt

__all__ = [
    "DetectionConfig",
    "DetectionResult",
    "Peak",
    "SurfaceFormatError",
    "SurfaceMap",
    "detect_spots",
    "read_surface_txt",
]

__version__ = "0.1.0"

