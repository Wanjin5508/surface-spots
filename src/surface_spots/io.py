"""Input parsing for tabular surface-scan files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np
from numpy.typing import NDArray


class SurfaceFormatError(ValueError):
    """Raised when an input file is not a rectangular X/Y/Z surface map."""


@dataclass(frozen=True)
class SurfaceMap:
    """A rectangular surface map and the metadata supplied by the scanner."""

    path: Path
    metadata: dict[str, str]
    x: NDArray[np.float64]
    y: NDArray[np.float64]
    z: NDArray[np.float64]
    x_unit: str
    y_unit: str
    z_unit: str

    @property
    def shape(self) -> tuple[int, int]:
        return self.z.shape


_DATA_SIZE_RE = re.compile(r"(\d+)\s*[xX]\s*(\d+)")


def _read_header(path: Path) -> tuple[dict[str, str], int]:
    metadata: dict[str, str] = {}
    with path.open("r", encoding="utf-8-sig", newline=None) as handle:
        for line_number, line in enumerate(handle):
            stripped = line.strip()
            if stripped.split() == ["X", "Y", "Z"]:
                return metadata, line_number
            if ":" in stripped:
                key, value = stripped.split(":", 1)
                metadata[key.strip()] = value.strip()
    raise SurfaceFormatError("No 'X Y Z' column header was found")


def _declared_shape(metadata: dict[str, str]) -> tuple[int, int] | None:
    value = metadata.get("Data Size")
    match = _DATA_SIZE_RE.search(value) if value else None
    if match is None:
        return None
    nx, ny = (int(part) for part in match.groups())
    return ny, nx


def _infer_shape(x_column: NDArray[np.float64], y_column: NDArray[np.float64]) -> tuple[int, int]:
    if len(x_column) == 0:
        raise SurfaceFormatError("The data table is empty")

    first_y = y_column[0]
    changed = np.flatnonzero(~np.isclose(y_column, first_y, rtol=0.0, atol=1e-12))
    nx = int(changed[0]) if len(changed) else len(y_column)
    if nx == 0 or len(y_column) % nx:
        raise SurfaceFormatError("Could not infer a rectangular grid from the X/Y columns")
    return len(y_column) // nx, nx


def read_surface_txt(file_path: str | Path) -> SurfaceMap:
    """Read scanner metadata and a row-major X/Y/Z surface table.

    The expected ordering is the format used by the supplied data: X changes
    fastest, followed by Y. Whitespace can be tabs, spaces, or a mixture.
    """

    path = Path(file_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(path)

    metadata, header_line = _read_header(path)
    try:
        table = np.loadtxt(
            path,
            dtype=np.float64,
            comments=None,
            skiprows=header_line + 1,
            usecols=(0, 1, 2),
            ndmin=2,
        )
    except ValueError as exc:
        raise SurfaceFormatError(f"Could not parse the X/Y/Z table: {exc}") from exc

    shape = _declared_shape(metadata) or _infer_shape(table[:, 0], table[:, 1])
    ny, nx = shape
    if len(table) != nx * ny:
        raise SurfaceFormatError(
            f"Data Size declares {nx} x {ny}, but the table contains {len(table)} rows"
        )

    x_grid = table[:, 0].reshape(shape)
    y_grid = table[:, 1].reshape(shape)
    z = table[:, 2].reshape(shape)
    x = x_grid[0].copy()
    y = y_grid[:, 0].copy()

    if not np.allclose(x_grid, x[None, :], rtol=0.0, atol=1e-9):
        raise SurfaceFormatError("X coordinates do not form a row-major rectangular grid")
    if not np.allclose(y_grid, y[:, None], rtol=0.0, atol=1e-9):
        raise SurfaceFormatError("Y coordinates do not form a row-major rectangular grid")
    if not np.all(np.isfinite(z)):
        raise SurfaceFormatError("Z contains NaN or infinite values")

    return SurfaceMap(
        path=path.resolve(),
        metadata=metadata,
        x=x,
        y=y,
        z=z,
        x_unit=metadata.get("X Unit", "unknown"),
        y_unit=metadata.get("Y Unit", "unknown"),
        z_unit=metadata.get("Z Unit", "unknown"),
    )
