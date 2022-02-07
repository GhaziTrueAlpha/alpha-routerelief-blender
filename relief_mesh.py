"""Tile fitting, IDW height fields and closed terrain mesh construction for RouteRelief."""
import math

from track_io import TrackError, project_track


class ReliefError(ValueError):
    pass


def _clamp(value, low, high):
    return low if value < low else high if value > high else value


def fit_track(projected, width_mm, margin_mm):
    if width_mm <= 2.0 * margin_mm:
        raise ReliefError("tile width must exceed twice the margin")
    xs = [p[0] for p in projected]
    ys = [p[1] for p in projected]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x, span_y = max_x - min_x, max_y - min_y
    longest = max(span_x, span_y)
    if longest <= 1e-9:
        raise TrackError("track has no horizontal extent")
    scale = (width_mm - 2.0 * margin_mm) / longest
    offset_x = (width_mm - span_x * scale) / 2.0
    offset_y = (width_mm - span_y * scale) / 2.0
    tile = [(offset_x + (x - min_x) * scale, offset_y + (y - min_y) * scale) for x, y in projected]
    meta = {"min_x": min_x, "min_y": min_y, "scale": scale, "offset_x": offset_x, "offset_y": offset_y}
    return tile, meta


class HeightField:
    def __init__(self, nx, ny, values):
        self.nx = nx
        self.ny = ny
        self.values = list(values)

    def sample(self, u, v):
        x = _clamp(u, 0.0, 1.0) * (self.nx - 1)
        y = _clamp(v, 0.0, 1.0) * (self.ny - 1)
        i0 = int(math.floor(x))
        j0 = int(math.floor(y))
        i1 = min(i0 + 1, self.nx - 1)
        j1 = min(j0 + 1, self.ny - 1)
        fx = x - i0
        fy = y - j0
        v00 = self.values[j0 * self.nx + i0]
        v10 = self.values[j0 * self.nx + i1]
        v01 = self.values[j1 * self.nx + i0]
        v11 = self.values[j1 * self.nx + i1]
        return (v00 * (1.0 - fx) + v10 * fx) * (1.0 - fy) + (v01 * (1.0 - fx) + v11 * fx) * fy

    @classmethod
    def from_points(cls, points, elevations, nx, ny, tile_width, power=2.0):
        if nx < 3 or ny < 3:
            raise ReliefError("resolution must be at least 3")
        if len(points) != len(elevations):
            raise ReliefError("points and elevations must have the same length")
        if len(points) < 2:
            raise ReliefError("at least two samples are needed for a height field")
        if len(points) > 160:
            stride = len(points) / 160.0
            indices = sorted({min(len(points) - 1, int(k * stride)) for k in range(160)})
            sample_points = [points[i] for i in indices]
            sample_elevations = [elevations[i] for i in indices]
        else:
            sample_points = list(points)
            sample_elevations = list(elevations)
        raw = []
        for j in range(ny):
            y = tile_width * j / (ny - 1)
            for i in range(nx):
                x = tile_width * i / (nx - 1)
                weight_sum = 0.0
                value_sum = 0.0
                for (px, py), ele in zip(sample_points, sample_elevations):
                    dx = x - px
                    dy = y - py
                    weight = 1.0 / (((dx * dx + dy * dy) ** (power / 2.0)) + 1e-6)
                    weight_sum += weight
                    value_sum += weight * ele
                raw.append(value_sum / weight_sum)
        low, high = min(raw), max(raw)
        if high - low < 1e-9:
            raise ReliefError("elevation data is flat; relief needs elevation change")
        span = high - low
        return cls(nx, ny, [(value - low) / span for value in raw])


def _terrain_mesh(heightfield, width_mm, base_mm, relief_mm, resolution):
    n = resolution
    top = []
    bottom = []
    for j in range(n):
        y = width_mm * j / (n - 1)
        for i in range(n):
            x = width_mm * i / (n - 1)
            z = base_mm + relief_mm * heightfield.sample(x / width_mm, y / width_mm)
            top.append((x, y, z))
            bottom.append((x, y, 0.0))
    vertices = top + bottom
    count = n * n

    def t(i, j):
        return j * n + i

    def b(i, j):
        return count + j * n + i

    faces = []
    for j in range(n - 1):
        for i in range(n - 1):
            faces.append((t(i, j), t(i + 1, j), t(i + 1, j + 1), t(i, j + 1)))
            faces.append((b(i, j), b(i, j + 1), b(i + 1, j + 1), b(i + 1, j)))
    for i in range(n - 1):
        faces.append((t(i + 1, 0), t(i, 0), b(i, 0), b(i + 1, 0)))
        faces.append((t(i, n - 1), t(i + 1, n - 1), b(i + 1, n - 1), b(i, n - 1)))
    for j in range(n - 1):
        faces.append((t(0, j), t(0, j + 1), b(0, j + 1), b(0, j)))
        faces.append((t(n - 1, j + 1), t(n - 1, j), b(n - 1, j), b(n - 1, j + 1)))
    return {"vertices": vertices, "faces": faces}


def build_relief(track, width_mm=120.0, base_mm=1.6, relief_mm=4.0, resolution=49, margin_mm=5.0, power=2.0):
    if width_mm <= 2.0 * margin_mm or base_mm <= 0 or relief_mm <= 0:
        raise ReliefError("width, margin, base and relief must define a positive tile")
    if not isinstance(resolution, int) or isinstance(resolution, bool) or not 5 <= resolution <= 401:
        raise ReliefError("resolution must be an integer from 5 to 401")
    projected = project_track(track)
    tile_metric, meta = fit_track(projected, width_mm, margin_mm)
    elevations = [point.ele for point in track.points]
    heightfield = HeightField.from_points(tile_metric, elevations, resolution, resolution, width_mm, power)
    terrain = _terrain_mesh(heightfield, width_mm, base_mm, relief_mm, resolution)
    return {
        "terrain": terrain,
        "meta": {
            "tile_width_mm": round(width_mm, 3), "resolution": resolution,
            "terrain_vertices": len(terrain["vertices"]), "elevation_min_m": round(min(elevations), 2),
            "elevation_max_m": round(max(elevations), 2), "base_mm": base_mm, "relief_mm": relief_mm,
        },
    }
