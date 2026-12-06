import ast
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import relief_mesh
import stl_export
import track_io
from relief_cli import main
from track_io import Track, TrackError, TrackPoint


def sample_track():
    return track_io.load_track(ROOT / "samples" / "ridge-loop.gpx")


class RouteReliefParsingTests(unittest.TestCase):
    def test_gpx_sample_and_projection(self):
        track = sample_track()
        self.assertEqual(track.name, "Ridge Loop")
        self.assertEqual(len(track.points), 10)
        projected = track_io.project_track(track)
        self.assertEqual(len(projected), 10)
        self.assertGreater(track_io.track_distance(projected), 500.0)
        resampled = track_io.resample_polyline(projected, 150.0)
        self.assertGreater(len(resampled), 3)
        self.assertEqual(resampled[0], projected[0])
        self.assertEqual(resampled[-1], projected[-1])
        original_length = track_io.track_distance(projected)
        resampled_length = track_io.track_distance(resampled)
        self.assertLessEqual(resampled_length, original_length + 1e-6)
        self.assertGreater(resampled_length, original_length * 0.95)

    def test_csv_aliases_comments_and_dedupe(self):
        text = "\ufeff# sample\nlatitude,longitude,elevation\n40.0,-105.0,1700\n40.001,-105.0,1710\n40.001,-105.0,1711\n40.002,-105.0,1720\n"
        track = track_io.parse_csv(text)
        self.assertEqual(len(track.points), 3)
        self.assertEqual(track.points[1].ele, 1710.0)
        sample = track_io.load_track(ROOT / "samples" / "canyon-spur.csv")
        self.assertEqual(len(sample.points), 8)
        self.assertEqual(sample.points[0].ele, 1680.0)

    def test_parsing_errors(self):
        with self.assertRaises(TrackError):
            track_io.parse_gpx("<gpx><trk><trkseg><trkpt lat='40' lon='-105'><ele>100</ele></trkpt></trkseg></trk></gpx>")
        with self.assertRaises(TrackError):
            track_io.parse_gpx("<not-xml")
        with self.assertRaises(TrackError):
            track_io.parse_gpx("<gpx><trkpt lat='40' lon='-105'/></gpx>")
        with self.assertRaises(TrackError):
            track_io.parse_gpx("<gpx><trkpt lat='95' lon='-105'><ele>1</ele></trkpt><trkpt lat='40' lon='-105'><ele>2</ele></trkpt></gpx>")
        good = "<gpx><trkpt lat='40' lon='-105'><ele>1</ele></trkpt><trkpt lat='40' lon='-105'><ele>2</ele></trkpt></gpx>"
        with self.assertRaises(TrackError):
            track_io.parse_gpx(good)
        cases = [
            "lat,lon,ele\n40,-105,1700\n",
            "lat,ele\n40,1700\n41,1701\n",
            "lat,lon,ele\n40,-105,abc\n41,-105,1701\n",
            "lat,lon,ele\n40,-105,1700\n95,-105,1701\n",
            "lat,lon,ele\n40,-105,1700\n40,-105,1702\n",
            "lat,lon,ele\n40,-105,1700\n40,-105,\n",
            "lat,lon,ele\n40,-105,1700\n41,-105\n",
        ]
        for text in cases:
            with self.assertRaises(TrackError, msg=text):
                track_io.parse_csv(text)
        with self.assertRaises(TrackError):
            track_io.resample_polyline([(0, 0), (1, 1)], 0)
        with self.assertRaises(TrackError):
            track_io.load_track(ROOT / "samples" / "missing.gpx")

    def test_load_track_sniffing_and_empty_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty.gpx"
            empty.write_text("  ", encoding="utf-8")
            with self.assertRaises(TrackError):
                track_io.load_track(empty)
            csvish = Path(tmp) / "track.txt"
            csvish.write_text("lat,lon,ele\n40,-105,1700\n40.001,-105,1710\n", encoding="utf-8")
            self.assertEqual(len(track_io.load_track(csvish).points), 2)
            gpxish = Path(tmp) / "track.dat"
            gpxish.write_text("<gpx><trkpt lat='40' lon='-105'><ele>1700</ele></trkpt><trkpt lat='40.001' lon='-105'><ele>1710</ele></trkpt></gpx>", encoding="utf-8")
            self.assertEqual(len(track_io.load_track(gpxish).points), 2)


class RouteReliefMeshTests(unittest.TestCase):
    def test_closed_terrain_and_ribbon(self):
        data = relief_mesh.build_relief(sample_track(), width_mm=60.0, base_mm=1.2, relief_mm=3.0, resolution=9, ribbon_width_mm=2.0)
        terrain = data["terrain"]
        ribbon = data["ribbon"]
        self.assertEqual(len(terrain["vertices"]), 2 * 81)
        self.assertEqual(len(terrain["faces"]), 2 * 64 + 4 * 8)
        report = stl_export.edge_stats(terrain)
        self.assertTrue(report["closed"])
        self.assertEqual(report["boundary_edges"], 0)
        self.assertEqual(report["nonmanifold_edges"], 0)
        self.assertEqual(report["orientation_conflicts"], 0)
        terrain_volume = stl_export.signed_volume(terrain)
        self.assertGreater(terrain_volume, 0.0)
        xs = [v[0] for v in terrain["vertices"]]
        ys = [v[1] for v in terrain["vertices"]]
        zs = [v[2] for v in terrain["vertices"]]
        self.assertAlmostEqual(min(xs), 0.0)
        self.assertAlmostEqual(max(xs), 60.0)
        self.assertAlmostEqual(min(ys), 0.0)
        self.assertAlmostEqual(max(ys), 60.0)
        self.assertAlmostEqual(min(zs), 0.0)
        self.assertLessEqual(max(zs), 4.2 + 1e-6)
        self.assertGreater(max(zs), 1.2)
        ribbon_report = stl_export.edge_stats(ribbon)
        self.assertTrue(ribbon_report["closed"])
        self.assertGreater(stl_export.signed_volume(ribbon), 0.0)
        sections = data["meta"]["route_sections"]
        self.assertEqual(len(ribbon["vertices"]), 4 * (sections + 1))
        self.assertEqual(len(ribbon["faces"]), 4 * sections + 2)
        self.assertGreater(data["meta"]["route_length_m"], 500.0)
        self.assertEqual(data["meta"]["tile_width_mm"], 60.0)

    def test_degenerate_inputs_raise(self):
        flat = Track((TrackPoint(40.0, -105.0, 100.0), TrackPoint(40.001, -105.0, 100.0), TrackPoint(40.002, -105.001, 100.0)), "flat")
        with self.assertRaises(relief_mesh.ReliefError):
            relief_mesh.build_relief(flat, width_mm=60.0, resolution=7)
        with self.assertRaises(TrackError):
            relief_mesh.fit_track([(0.0, 0.0), (0.0, 0.0)], 60.0, 5.0)
        with self.assertRaises(relief_mesh.ReliefError):
            relief_mesh.build_relief(sample_track(), width_mm=8.0, resolution=9)
        with self.assertRaises(relief_mesh.ReliefError):
            relief_mesh.build_relief(sample_track(), width_mm=60.0, resolution=4)
        with self.assertRaises(relief_mesh.ReliefError):
            relief_mesh.build_relief(sample_track(), width_mm=60.0, resolution=9, ribbon_width_mm=float("nan"))
        with self.assertRaises(TrackError):
            relief_mesh.build_relief(Track((TrackPoint(40.0, -105.0, 100.0), TrackPoint(40.0, -105.0, 120.0)), "vertical"), width_mm=60.0, resolution=9)

    def test_binary_stl_format(self):
        data = relief_mesh.build_relief(sample_track(), width_mm=60.0, base_mm=1.2, relief_mm=3.0, resolution=9, ribbon_width_mm=2.0)
        terrain_metrics = stl_export.mesh_metrics(data["terrain"])
        ribbon_metrics = stl_export.mesh_metrics(data["ribbon"])
        self.assertTrue(terrain_metrics["closed"])
        self.assertTrue(ribbon_metrics["closed"])
        payload = stl_export.binary_stl([data["terrain"], data["ribbon"]], header="Unit Test Tile")
        total_triangles = terrain_metrics["triangles"] + ribbon_metrics["triangles"]
        self.assertEqual(len(payload), 84 + 50 * total_triangles)
        self.assertTrue(payload[:14].startswith(b"Unit Test Tile"))
        with self.assertRaises(ValueError):
            stl_export.binary_stl([], header="empty")


class RouteReliefCliTests(unittest.TestCase):
    def test_cli_json_report_and_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "ridge.stl"
            out = io.StringIO()
            with redirect_stdout(out):
                rc = main([str(ROOT / "samples" / "ridge-loop.gpx"), "--out", str(out_file), "--width", "60", "--resolution", "9", "--json"])
            self.assertEqual(rc, 0)
            report = json.loads(out.getvalue())
            self.assertTrue(report["terrain"]["closed"])
            self.assertTrue(report["ribbon"]["closed"])
            self.assertEqual(report["terrain"]["nonmanifold_edges"], 0)
            self.assertEqual(report["stl_bytes"], out_file.stat().st_size)
            self.assertEqual(report["stl_triangles"], (report["stl_bytes"] - 84) // 50)
            self.assertTrue(out_file.read_bytes()[:13].startswith(b"RouteRelief "))
            out = io.StringIO()
            with redirect_stdout(out):
                rc = main([str(ROOT / "samples" / "canyon-spur.csv"), "--out", str(Path(tmp) / "canyon.stl"), "--width", "60", "--resolution", "9"])
            self.assertEqual(rc, 0)
            self.assertIn("terrain closed=True, ribbon closed=True", out.getvalue())

    def test_cli_rejects_bad_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = [str(ROOT / "samples" / "ridge-loop.gpx"), "--out", str(Path(tmp) / "x.stl")]
            cases = [
                base + ["--width", "10"], base + ["--resolution", "3"], base + ["--base", "nan"],
                ["missing.gpx", "--out", str(Path(tmp) / "x.stl")], base + ["--ribbon-width", "99"],
            ]
            for argv in cases:
                with redirect_stderr(io.StringIO()) as err:
                    with self.assertRaises(SystemExit) as ctx:
                        main(argv)
                self.assertEqual(ctx.exception.code, 2)
                self.assertIn("error:", err.getvalue())

    def test_addon_source_is_valid_python(self):
        for filename in ("route_relief.py", "relief_cli.py", "relief_mesh.py", "track_io.py", "stl_export.py"):
            source = (ROOT / filename).read_text(encoding="utf-8")
            ast.parse(source, filename=filename)
        addon = (ROOT / "route_relief.py").read_text(encoding="utf-8")
        self.assertIn('"name": "RouteRelief"', addon)
        self.assertIn("stl_export", addon)
        self.assertIn("export_mesh.stl", addon)
        self.assertIn("ROUTERELIEF_OT_build", addon)
        self.assertIn("bl_idname = \"route_relief.build_tile\"", addon)


if __name__ == "__main__":
    unittest.main()
