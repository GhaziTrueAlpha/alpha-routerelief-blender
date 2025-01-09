"""Binary STL serialization and topology metrics for RouteRelief meshes."""
import math
import struct


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(v):
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if length < 1e-12:
        return (0.0, 0.0, 0.0)
    return (v[0] / length, v[1] / length, v[2] / length)


def _triangles(mesh):
    vertices = mesh["vertices"]
    for face in mesh["faces"]:
        if len(face) < 3:
            continue
        a = vertices[face[0]]
        for i in range(1, len(face) - 1):
            yield a, vertices[face[i]], vertices[face[i + 1]]


def binary_stl(meshes, header="RouteRelief"):
    if isinstance(meshes, dict):
        meshes = [meshes]
    if not meshes:
        raise ValueError("at least one mesh is required")
    header_bytes = header.encode("ascii", "replace")[:80].ljust(80, b"\0")
    triangles = [tri for mesh in meshes for tri in _triangles(mesh)]
    if not triangles:
        raise ValueError("meshes contain no triangles")
    out = bytearray(header_bytes + struct.pack("<I", len(triangles)))
    for a, b, c in triangles:
        normal = _unit(_cross(_sub(b, a), _sub(c, a)))
        out += struct.pack("<12fH", *normal, *a, *b, *c, 0)
    return bytes(out)


def write_stl(path, meshes, header="RouteRelief"):
    data = binary_stl(meshes, header)
    with open(path, "wb") as handle:
        handle.write(data)
    return len(data)


def signed_volume(mesh):
    total = 0.0
    for a, b, c in _triangles(mesh):
        total += (
            a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0])
        ) / 6.0
    return total


def edge_stats(mesh, digits=6):
    directions = {}
    edges = {}
    for face in mesh["faces"]:
        keys = [tuple(round(v, digits) for v in mesh["vertices"][i]) for i in face]
        for i in range(len(keys)):
            a = keys[i]
            b = keys[(i + 1) % len(keys)]
            if a == b:
                continue
            low, high = (a, b) if a < b else (b, a)
            edges[(low, high)] = edges.get((low, high), 0) + 1
            directions[(a, b)] = directions.get((a, b), 0) + 1
    boundary = sum(1 for count in edges.values() if count == 1)
    nonmanifold = sum(1 for count in edges.values() if count > 2)
    conflicts = sum(
        1 for (low, high), count in edges.items()
        if count == 2 and (directions.get((low, high), 0) != 1 or directions.get((high, low), 0) != 1)
    )
    return {
        "edges": len(edges), "boundary_edges": boundary, "nonmanifold_edges": nonmanifold,
        "orientation_conflicts": conflicts, "closed": boundary == 0 and nonmanifold == 0 and conflicts == 0,
    }


def mesh_metrics(mesh):
    stats = edge_stats(mesh)
    triangles = sum(max(0, len(face) - 2) for face in mesh["faces"])
    return {
        "vertices": len(mesh["vertices"]), "faces": len(mesh["faces"]), "triangles": triangles,
        "closed": stats["closed"], "boundary_edges": stats["boundary_edges"],
        "nonmanifold_edges": stats["nonmanifold_edges"], "orientation_conflicts": stats["orientation_conflicts"],
        "signed_volume_mm3": round(signed_volume(mesh), 2),
    }
