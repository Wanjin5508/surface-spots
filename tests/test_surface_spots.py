from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import numpy as np

from surface_spots.detection import DetectionConfig, detect_spots
from surface_spots.io import SurfaceFormatError, SurfaceMap, read_surface_txt


class SurfaceReaderTests(unittest.TestCase):
    def test_reads_metadata_coordinates_and_grid(self) -> None:
        content = """Data Size:\t3 x 2
Surface Size:\t2.0 x 1.0
X Unit:\tMicroMeter
Y Unit:\tMicroMeter
Z Unit:\tNanoMeter

X Y Z
0 0 -1
1 0 2
2 0 3
0 1 4
1 1 5
2 1 6
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "surface.txt"
            path.write_text(content, encoding="utf-8")
            surface = read_surface_txt(path)

        np.testing.assert_array_equal(surface.x, [0.0, 1.0, 2.0])
        np.testing.assert_array_equal(surface.y, [0.0, 1.0])
        np.testing.assert_array_equal(surface.z, [[-1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
        self.assertEqual(surface.z_unit, "NanoMeter")

    def test_rejects_wrong_declared_size(self) -> None:
        content = "Data Size: 2 x 2\nX Y Z\n0 0 1\n1 0 2\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.txt"
            path.write_text(content, encoding="utf-8")
            with self.assertRaises(SurfaceFormatError):
                read_surface_txt(path)


class DetectionTests(unittest.TestCase):
    @staticmethod
    def _surface(z: np.ndarray) -> SurfaceMap:
        return SurfaceMap(
            path=Path("synthetic.txt"),
            metadata={},
            x=np.arange(z.shape[1], dtype=float),
            y=np.arange(z.shape[0], dtype=float),
            z=z,
            x_unit="px",
            y_unit="px",
            z_unit="nm",
        )

    def test_watershed_separates_close_connected_spots(self) -> None:
        yy, xx = np.mgrid[:64, :64]
        z = (
            4.0 * np.exp(-((xx - 24) ** 2 + (yy - 32) ** 2) / (2 * 5.0**2))
            + 3.5 * np.exp(-((xx - 40) ** 2 + (yy - 32) ** 2) / (2 * 5.0**2))
            + 0.003 * xx
        )
        result = detect_spots(
            self._surface(z),
            DetectionConfig(
                background_sigma=15,
                threshold=0.25,
                min_area=1,
                marker_sigma=1,
                marker_prominence=0.15,
            ),
        )

        self.assertEqual(len(result.peaks), 2)
        self.assertLess(result.peaks[0].peak_col, result.peaks[1].peak_col)
        self.assertTrue(all(peak.area_pixels > 0 for peak in result.peaks))

    def test_reports_raw_and_background_corrected_height(self) -> None:
        yy, xx = np.mgrid[:48, :48]
        baseline = 10.0 + 0.02 * xx
        z = baseline + 5.0 * np.exp(-((xx - 24) ** 2 + (yy - 20) ** 2) / 18.0)
        result = detect_spots(
            self._surface(z),
            DetectionConfig(
                background_sigma=12,
                threshold=0.5,
                min_area=1,
                marker_sigma=1,
                marker_prominence=0.1,
            ),
        )

        self.assertEqual(len(result.peaks), 1)
        peak = result.peaks[0]
        self.assertAlmostEqual(peak.peak_z_raw - peak.local_background_z, peak.peak_height)
        self.assertGreater(peak.peak_z_raw, peak.peak_height)


if __name__ == "__main__":
    unittest.main()
