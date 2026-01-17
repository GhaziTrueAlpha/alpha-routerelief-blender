# RouteRelief install and print workflow

## Blender add-on
1. Copy track_io.py, relief_mesh.py and route_relief.py into your Blender scripts/addons folder (Blender 3.6 or 4.x).
2. Open Edit > Preferences > Add-ons, search for RouteRelief and enable the checkbox.
3. In the 3D Viewport press N, open the RouteRelief sidebar tab, and pick a GPX or CSV file.
4. Choose tile width, base thickness, relief height, grid resolution and ribbon width, then click Build Relief Tile.
5. The add-on creates RouteRelief_Terrain and RouteRelief_Route as separate mesh objects, selected for export. Enable Export STL on build for a one-click binary STL.

## Headless CLI
Run: python relief_cli.py samples/ridge-loop.gpx --out ridge.stl --json
The CLI uses the same pure-Python core with no Blender dependency. Use resolution 65 to 101 for final prints; resolution 33 to 49 is fast for previews.

## Printing notes
- Lay the tile flat with its bottom on the bed. No supports are needed because the terrain is a solid relief block.
- The route ribbon sits 0.05 mm above the terrain with 0.45 mm thickness so it fuses into the top layers during slicing.
- For a two-color look, add a filament change at the ribbon top height.
- GPX tracks need elevation; CSV files need lat, lon and ele (or latitude, longitude, elevation) columns.
