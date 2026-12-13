"""Small orthographic thumbnails from verified mesh data."""

from math import isfinite
from struct import iter_unpack

from PIL import Image, ImageDraw

from app.services.fbx_preview import validate_fbx
from app.services.sprite_preview import Unsupported, png


def fbx_mesh(data):
    arrays = {}

    def collect(node, kind, count, raw):
        if node in arrays or count > 90_000:
            raise Unsupported("Multiple meshes or excessive mesh complexity.")
        if (node, chr(kind)) not in {(b"Vertices", "d"), (b"Vertices", "f"), (b"PolygonVertexIndex", "i")}:
            raise Unsupported("Unsupported mesh array.")
        arrays[node] = (chr(kind), raw)

    validate_fbx(data, collect)
    if set(arrays) != {b"Vertices", b"PolygonVertexIndex"}:
        raise Unsupported("No supported FBX mesh.")
    scalar, raw = arrays[b"Vertices"]
    if len(raw) % (24 if scalar == "d" else 12):
        raise ValueError("Incomplete vertex")
    vertices = list(iter_unpack("<" + scalar * 3, raw))
    faces, polygon = [], []
    for (index,) in iter_unpack("<i", arrays[b"PolygonVertexIndex"][1]):
        polygon.append(index if index >= 0 else -index - 1)
        if len(polygon) > 64:
            raise Unsupported("Mesh polygon exceeds preview limits.")
        if index < 0:
            faces.append(polygon)
            polygon = []
    if polygon:
        raise ValueError("Incomplete polygon")
    return vertices, faces


def obj_mesh(data):
    vertices, faces = [], []
    for line in data.decode("utf-8").splitlines():
        if len(line) > 8192:
            raise Unsupported("OBJ line exceeds preview limits.")
        tokens = line.split('#', 1)[0].split()
        if not tokens:
            continue
        kind, *fields = tokens
        if kind == "v" and len(fields) >= 3:
            vertices.append(tuple(map(float, fields[:3])))
        if kind == "f":
            polygon = [int(field.split("/")[0]) for field in fields]
            faces.append([i - 1 if i > 0 else len(vertices) + i if i < 0 else -1 for i in polygon])
        if len(vertices) > 30_000 or len(faces) > 20_000:
            raise Unsupported("OBJ exceeds preview mesh limits.")
    return vertices, faces


def geometry_thumbnail(data, extension):
    vertices, faces = fbx_mesh(data) if extension == ".fbx" else obj_mesh(data)
    if not vertices or not faces or len(faces) > 20_000 or any(
        not all(isfinite(v) and abs(v) < 1e12 for v in vertex) for vertex in vertices
    ):
        raise Unsupported("No bounded renderable geometry.")
    if any(len(face) < 3 or len(face) > 64 or any(i < 0 or i >= len(vertices) for i in face) for face in faces):
        raise Unsupported("Unsupported mesh topology.")
    projected = [(0.8*x-0.6*z, 0.36*x-0.8*y+0.48*z, 0.48*x+0.6*y+0.64*z) for x,y,z in vertices]
    left, top = min(x for x,_,_ in projected), min(y for _,y,_ in projected)
    w = max(x for x,_,_ in projected) - left
    h = max(y for _,y,_ in projected) - top
    if max(w, h) < 1e-9:
        raise Unsupported("Empty projected mesh.")
    scale = 206 / max(w,h)
    points = [((x-left-w/2)*scale+128, (y-top-h/2)*scale+128) for x,y,_ in projected]
    image = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(image)
    for face in sorted(faces, key=lambda f: sum(projected[i][2] for i in f)/len(f)):
        a,b,c = (projected[i] for i in face[:3])
        area = (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        color = (128, 146, 175) if area < 0 else (180, 194, 219)
        draw.polygon([points[i] for i in face], fill=color, outline=(73, 83, 105))
    return png(image)

