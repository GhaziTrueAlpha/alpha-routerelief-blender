# RouteRelief for Blender

Hikers and trail groups want 3D-printable relief keepsakes of a GPX route, not screenshot-traced blobs. RouteRelief turns GPX or CSV tracks into a watertight inverse-distance terrain tile with a draped solid route ribbon, either as a Blender add-on or a headless CLI that exports binary STL.

**Stack:** CAD - Blender  
**Edition:** Public  
**Maintainer:** Alpha Insiders

## Features
- Parse GPX tracks and CSV files with lat, lon, elevation columns and project them into local metres
- Build a closed terrain tile from an inverse-distance weighted height field normalized to the requested relief
- Drape a closed raised route ribbon over the terrain and export both meshes as one binary STL
- Install as a Blender 3.6/4.x sidebar add-on or run headlessly with JSON build reports

## Quick start
```bash
python relief_cli.py samples/ridge-loop.gpx --out ridge.stl --json ; python relief_cli.py samples/canyon-spur.csv --out canyon.stl --width 100 ; python tests/test_route_relief.py
```

## Project layout
- `CHANGELOG.md`
- `LICENSE`
- `README.md`
- `VERSION`
- `docs/DEVLOG.md`
- `docs/blender-workflow.md`
- `relief_cli.py`
- `relief_mesh.py`
- `route_relief.py`
- `samples/canyon-spur.csv`
- `samples/ridge-loop.gpx`
- `stl_export.py`
- `tests/test_route_relief.py`
- `track_io.py`

## Versioning
This repository follows a versioned commit timeline: each commit in the history records a concrete milestone, starting from 0.1.0 up to v1.0.0. See `CHANGELOG.md` for the full release timeline.

## License
MIT © 2026 Alpha Insiders
