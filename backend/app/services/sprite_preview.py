"""Bounded readers for Unity sprite references and importer rectangles."""

import math
import re
from io import BytesIO

from PIL import Image

REFERENCE = r"\{fileID: (-?\d+), guid: ([0-9a-fA-F]{32}), type: \d+\}"
SPRITE = re.compile(r"^  m_Sprite: " + REFERENCE + r"\s*$", re.M)
KEY = re.compile(r"^    - time: ([\d.eE+-]+)\s*\n      value: " + REFERENCE + r"\s*$", re.M)


class Unsupported(ValueError):
    """The available inputs cannot produce a faithful preview."""


def sprite_sequence(source, animation):
    if not animation:
        refs = SPRITE.findall(source)
        renderers = len(re.findall(r"^SpriteRenderer:\s*$", source, re.M))
        if renderers != 1 or len(refs) != 1:
            raise Unsupported("This preview needs one serialized sprite renderer.")
        file_id, guid = refs[0]
        return [(0, file_id, guid.lower())], 0, False

    curves = re.search(r"^  m_PPtrCurves:\s*\n(.*?)(?=^  m_)", source, re.M | re.S)
    if not curves or len(re.findall(r"^  - curve:", curves[1], re.M)) != 1:
        raise Unsupported("A single sprite animation track is required.")
    track = curves[1]
    if not re.search(r"^    attribute: m_Sprite[ \t]*$", track, re.M) or not re.search(
        r"^    classID: 212[ \t]*$", track, re.M
    ):
        raise Unsupported("This clip has no supported sprite track.")
    frames = [(float(t), fid, guid.lower()) for t, fid, guid in KEY.findall(track)]
    end = re.search(r"^    m_StopTime: ([\d.eE+-]+)", source, re.M)
    duration = float(end[1]) if end else 0
    if (not 1 <= len(frames) <= 48 or len(frames) != len(re.findall(r"^    - time:", track, re.M))
        or not math.isfinite(duration) or not 0 < duration <= 30
        or frames[0][0] != 0 or frames[-1][0] > duration
        or any(not math.isfinite(t) or not 0 <= t <= duration for t, _, _ in frames)
        or any(a[0] >= b[0] for a, b in zip(frames, frames[1:]))):
        raise Unsupported("The sprite timeline is incomplete or exceeds preview limits.")
    return frames, duration, bool(re.search(r"^    m_LoopTime: 1\s*$", source, re.M))


def sprite_rect(meta, file_id, width, height):
    if re.search(r"^  spriteMode: 1\s*$", meta, re.M) and file_id == "21300000":
        return (0, 0, width, height)
    if not re.search(r"^  spriteMode: 2\s*$", meta, re.M):
        raise Unsupported("This texture has no supported sprite importer metadata.")
    table = dict(re.findall(r"^  - first:\s*\n      213: (-?\d+)\s*\n    second: (.+)$", meta, re.M))
    table.update(re.findall(r"^    (-?\d+): ([^\r\n]+)$", meta, re.M))
    for block in re.split(r"^    - serializedVersion: \d+\s*$", meta, flags=re.M)[1:]:
        name = re.search(r"^      name: (.+)$", block, re.M)
        internal = re.search(r"^      internalID: (-?\d+)\s*$", block, re.M)
        if (internal and internal[1] == file_id and file_id != "0") or (
            name and table.get(file_id) == name[1].strip()
        ):
            rect = re.search(
                r"^      rect:\s*\n        serializedVersion: \d+\s*\n        x: (\d+)\s*\n"
                r"        y: (\d+)\s*\n        width: (\d+)\s*\n        height: (\d+)",
                block, re.M,
            )
            if rect:
                x, y, w, h = map(int, rect.groups())
                if 0 < w <= 1024 and 0 < h <= 1024 and x + w <= width and y + h <= height:
                    return (x, height - y - h, x + w, height - y)
    raise Unsupported("The referenced sprite rectangle could not be verified.")


def png(image):
    result = BytesIO()
    image.save(result, format="PNG")
    return result.getvalue()


def sprite_images(data, meta, ids):
    with Image.open(BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as image:
        if not 0 < image.width * image.height <= 8_000_000:
            raise Unsupported("The sprite sheet exceeds the preview pixel limit.")
        rgba = image.convert("RGBA")
        return {fid: png(rgba.crop(sprite_rect(meta, fid, image.width, image.height))) for fid in ids}
