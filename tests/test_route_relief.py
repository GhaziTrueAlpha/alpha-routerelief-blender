import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import relief_mesh
import stl_export
import track_io


class RouteReliefCoreTests(unittest.TestCase):
    def test_gpx_sample_builds_closed_meshes(self):
        track = track_io.load_track(ROOT / "samples" / "ridge-loop.gpx")
        self.assertEqual(track.name, "Ridge Loop")
        data = relief_mesh.build_relief(track, width_mm=60.0, base_mm=1.2, relief_mm=3.0, resolution=9, ribbon_width_mm=2.0)
        self.assertTrue(stl_export.edge_stats(data["terrain"])["closed"])
        self.assertTrue(stl_export.edge_stats(data["ribbon"])["closed"])
        self.assertGreater(stl_export.signed_volume(data["terrain"]), 0.0)

    def test_resample_keeps_length(self):
        projected = track_io.project_track(track_io.load_track(ROOT / "samples" / "ridge-loop.gpx"))
        total = track_io.track_distance(projected)
        resampled = track_io.resample_polyline(projected, 150.0)
        self.assertAlmostEqual(track_io.track_distance(resampled), total, places=2)
        self.assertEqual(resampled[0], projected[0])
        self.assertEqual(resampled[-1], projected[-1])


if __name__ == "__main__":
    unittest.main()
