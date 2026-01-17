#!/usr/bin/env python3
"""Command-line companion for RouteRelief; builds tiles without opening Blender."""
import argparse
import json
import sys
from pathlib import Path

import relief_mesh
import stl_export
import track_io


def build_parser():
    parser = argparse.ArgumentParser(description="Build a 3D-printable relief tile from a GPX or CSV track.")
    parser.add_argument("track", help="GPX or CSV track file")
    parser.add_argument("--out", required=True, help="output binary STL path")
    parser.add_argument("--width", type=float, default=120.0, help="square tile width in mm")
    parser.add_argument("--base", type=float, default=1.6, help="solid base thickness in mm")
    parser.add_argument("--relief", type=float, default=4.0, help="terrain relief height in mm")
    parser.add_argument("--resolution", type=int, default=49, help="grid resolution per side")
    parser.add_argument("--ribbon-width", type=float, default=2.4, help="route ribbon width in mm")
    parser.add_argument("--json", action="store_true", help="print a JSON build report")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        track = track_io.load_track(args.track)
        data = relief_mesh.build_relief(
            track, width_mm=args.width, base_mm=args.base, relief_mm=args.relief,
            resolution=args.resolution, ribbon_width_mm=args.ribbon_width,
        )
        written = stl_export.write_stl(args.out, [data["terrain"], data["ribbon"]], header="RouteRelief " + Path(args.track).stem)
    except (track_io.TrackError, relief_mesh.ReliefError, ValueError, OSError) as exc:
        sys.stderr.write("error: " + str(exc) + "\n")
        return 2
    report = dict(data["meta"])
    report.update({
        "stl_bytes": written, "stl_triangles": (written - 84) // 50,
        "terrain": stl_export.mesh_metrics(data["terrain"]), "ribbon": stl_export.mesh_metrics(data["ribbon"]),
    })
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Wrote {args.out}: {report['stl_bytes']} bytes, route {report['route_length_m']:.0f} m, {report['route_sections']} ribbon sections, terrain closed={report['terrain']['closed']}, ribbon closed={report['ribbon']['closed']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
