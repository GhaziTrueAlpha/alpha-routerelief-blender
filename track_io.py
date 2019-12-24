"""GPX track parsing for RouteRelief."""
from dataclasses import dataclass
import math
import xml.etree.ElementTree as ET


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
    try:
        value = float(str(text).strip())
    except (TypeError, ValueError):
        raise TrackError(label + " is not a number")
    if not math.isfinite(value):
        raise TrackError(label + " must be finite")
    return value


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
            lat = float(node.attrib["lat"])
            lon = float(node.attrib["lon"])
        except (KeyError, ValueError):
            raise TrackError("GPX point needs numeric lat and lon attributes")
        if not (math.isfinite(lat) and math.isfinite(lon)):
            raise TrackError("GPX coordinates must be finite")
        ele_text = None
        for child in node:
            if _local_name(child.tag) == "ele":
                ele_text = child.text
                break
        if ele_text is None or not str(ele_text).strip():
            raise TrackError("GPX point is missing elevation")
        points.append(TrackPoint(lat, lon, _finite_float(ele_text, "elevation")))
    if len(points) < 2:
        raise TrackError("GPX track needs at least two points")
    return Track(tuple(points), name)


def load_track(path):
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise TrackError("cannot read track: " + str(exc))
    if not text.strip():
        raise TrackError("track file is empty")
    suffix = str(path).lower()
    if suffix.endswith(".gpx") or text.lstrip().startswith("<"):
        return parse_gpx(text)
    raise TrackError("unsupported track format for this release; expected .gpx")
