"""GPX/CSV track loading, local projection and polyline resampling for RouteRelief."""
from dataclasses import dataclass
import csv
import io
import math
import xml.etree.ElementTree as ET

EARTH_RADIUS_M = 6371000.0


class TrackError(ValueError):
    pass


@dataclass(frozen=True)
class TrackPoint:
    lat: float
    lon: float
    ele: float


@dataclass(frozen=True)
class Track:
    points: tuple
    name: str = "route"


def _local_name(tag):
    return tag.rsplit("}", 1)[-1]


def _finite_float(text, label):
    if text is None:
        raise TrackError(label + " is missing")
    try:
        value = float(str(text).strip())
    except (TypeError, ValueError):
        raise TrackError(label + " is not a number")
    if not math.isfinite(value):
        raise TrackError(label + " must be finite")
    return value


def _check_latlon(lat, lon, label="track point"):
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise TrackError(label + " coordinates are out of range")
    return lat, lon


def _dedupe(points):
    cleaned = []
    for point in points:
        if cleaned and abs(point.lat - cleaned[-1].lat) < 1e-12 and abs(point.lon - cleaned[-1].lon) < 1e-12:
            continue
        cleaned.append(point)
    return tuple(cleaned)


def parse_gpx(text):
    try:
        root = ET.fromstring(text)
    except (ET.ParseError, TypeError) as exc:
        raise TrackError(f"invalid GPX XML: {exc}")
    name = "route"
    for element in root.iter():
        if _local_name(element.tag) == "name" and element.text and element.text.strip():
            name = element.text.strip()
            break
    points = []
    for node in root.iter():
        if _local_name(node.tag) not in ("trkpt", "rtept"):
            continue
        try:
            lat = _finite_float(node.attrib["lat"], "latitude")
            lon = _finite_float(node.attrib["lon"], "longitude")
        except KeyError:
            raise TrackError("GPX point needs lat and lon attributes")
        _check_latlon(lat, lon, "GPX")
        ele_text = None
        for child in node:
            if _local_name(child.tag) == "ele":
                ele_text = child.text
                break
        points.append(TrackPoint(lat, lon, _finite_float(ele_text, "elevation")))
    if len(points) < 2:
        raise TrackError("GPX track needs at least two points")
    cleaned = _dedupe(points)
    if len(cleaned) < 2:
        raise TrackError("GPX track needs at least two distinct points")
    return Track(cleaned, name)


def parse_csv(text):
    text = str(text).lstrip("\ufeff")
    lines = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if len(lines) < 3:
        raise TrackError("CSV track needs a header and at least two data rows")
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    normalized = {}
    for raw in reader.fieldnames or []:
        key = raw.replace("\ufeff", "").strip().lower() if raw else ""
        if key and key not in normalized:
            normalized[key] = raw

    def pick(aliases, label):
        for alias in aliases:
            if alias in normalized:
                return normalized[alias]
        raise TrackError("CSV track is missing column: " + label)

    lat_col = pick(("lat", "latitude"), "lat")
    lon_col = pick(("lon", "lng", "longitude"), "lon")
    ele_col = pick(("ele", "elev", "elevation", "alt", "altitude", "altitude_m"), "ele")
    points = []
    for row_number, row in enumerate(reader, start=2):
        lat = _finite_float(row.get(lat_col), f"row {row_number} lat")
        lon = _finite_float(row.get(lon_col), f"row {row_number} lon")
        _check_latlon(lat, lon, f"CSV row {row_number}")
        points.append(TrackPoint(lat, lon, _finite_float(row.get(ele_col), f"row {row_number} elevation")))
    if len(points) < 2:
        raise TrackError("CSV track needs at least two data rows")
    cleaned = _dedupe(points)
    if len(cleaned) < 2:
        raise TrackError("CSV track needs at least two distinct points")
    return Track(cleaned, "route")


def load_track(path):
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise TrackError("cannot read track: " + str(exc))
    if not text.strip():
        raise TrackError("track file is empty")
    suffix = str(path).lower()
    if suffix.endswith(".gpx"):
        return parse_gpx(text)
    if suffix.endswith(".csv"):
        return parse_csv(text)
    return parse_gpx(text) if text.lstrip().startswith("<") else parse_csv(text)


def project_track(track):
    points = track.points if hasattr(track, "points") else tuple(track)
    if len(points) < 2:
        raise TrackError("at least two points are required for projection")
    lat0 = sum(point.lat for point in points) / len(points)
    lon0 = sum(point.lon for point in points) / len(points)
    cos_lat = math.cos(math.radians(lat0))
    projected = []
    for point in points:
        x = math.radians(point.lon - lon0) * EARTH_RADIUS_M * cos_lat
        y = math.radians(point.lat - lat0) * EARTH_RADIUS_M
        projected.append((x, y))
    return projected


def track_distance(points):
    total = 0.0
    for a, b in zip(points, points[1:]):
        total += math.hypot(b[0] - a[0], b[1] - a[1])
    return total


def resample_polyline(points, spacing_m):
    if isinstance(spacing_m, bool) or not isinstance(spacing_m, (int, float)) or not math.isfinite(spacing_m) or spacing_m <= 0:
        raise TrackError("spacing_m must be a positive finite number")
    if len(points) < 2:
        raise TrackError("resampling needs at least two points")
    cumulative = [0.0]
    for a, b in zip(points, points[1:]):
        cumulative.append(cumulative[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    total = cumulative[-1]
    if total <= 1e-9:
        raise TrackError("track has zero horizontal length")
    count = max(1, min(4000, int(math.ceil(total / spacing_m))))
    out = [tuple(points[0])]
    segment = 0
    for k in range(1, count):
        target = total * k / count
        while segment < len(points) - 2 and cumulative[segment + 1] <= target:
            segment += 1
        span = cumulative[segment + 1] - cumulative[segment]
        t = 0.0 if span <= 1e-12 else (target - cumulative[segment]) / span
        a, b = points[segment], points[segment + 1]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    out.append(tuple(points[-1]))
    return out
