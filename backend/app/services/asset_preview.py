"""Bounded inspection of imported assets. Original bytes remain in managed storage."""

import codecs
import re
from dataclasses import dataclass
from typing import BinaryIO

from app.config import settings

IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
AUDIO = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".flac": "audio/flac"}
FONTS = {".ttf": "font/ttf", ".otf": "font/otf", ".woff": "font/woff", ".woff2": "font/woff2"}
MODELS = {".fbx", ".obj"}
UNITY = {".prefab", ".unity", ".mat", ".asset", ".anim", ".controller", ".overridecontroller",
         ".lighting", ".mask", ".mixer", ".curves", ".physicmaterial", ".physicsmaterial2d", ".rendertexture"}
TEXT = {".cs", ".shader", ".cginc", ".hlsl", ".json", ".yaml", ".yml", ".xml", ".txt", ".md",
        ".cfg", ".ini", ".config", ".asmdef", ".asmref", ".inputactions", ".uss"}


@dataclass(frozen=True)
class Format:
    kind: str
    mime: str = "application/octet-stream"


def format_for(extension: str) -> Format | None:
    for kind, formats in (("image", IMAGES), ("audio", AUDIO), ("font", FONTS)):
        if extension in formats:
            return Format(kind, formats[extension])
    for kind, formats in (("model", MODELS), ("unity", UNITY), ("text", TEXT)):
        if extension in formats:
            return Format(kind)
    return None


def text_prefix(source: BinaryIO, size: int) -> str:
    limit = min(settings.PREVIEW_MAX_TEXT_BYTES, 1024 * 1024)
    data = source.read(limit)
    encoding = "utf-8-sig"
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    value = codecs.getincrementaldecoder(encoding)().decode(data, final=size <= limit)
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value):
        raise ValueError("Binary content")
    return value


def matches_signature(extension: str, prefix: bytes) -> bool:
    signatures = {
        ".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff",
        ".ogg": b"OggS", ".flac": b"fLaC", ".woff": b"wOFF", ".woff2": b"wOF2",
        ".otf": b"OTTO",
    }
    if extension in signatures:
        return prefix.startswith(signatures[extension])
    if extension in {".wav", ".webp"}:
        return prefix.startswith(b"RIFF") and prefix[8:12] == (b"WAVE" if extension == ".wav" else b"WEBP")
    if extension == ".ttf":
        return prefix.startswith((b"\x00\x01\x00\x00", b"true"))
    if extension == ".mp3":
        return prefix.startswith(b"ID3") or len(prefix) >= 2 and prefix[0] == 255 and prefix[1] & 224 == 224
    if extension == ".fbx":
        return prefix.startswith(b"Kaydara FBX Binary  \x00\x1a\x00")
    if extension == ".obj":
        return bool(re.search(rb"(?m)^\s*(?:v|vn|vt|f|l)\s+", prefix))
    return False


def byte_range(value: str, length: int) -> tuple[int, int]:
    match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", value)
    if not match or not length or not any(match.groups()):
        raise ValueError("Invalid range")
    first, last = match.groups()
    if not first:
        suffix = int(last)
        if suffix == 0:
            raise ValueError("Invalid suffix")
        return max(0, length - suffix), length - 1
    start = int(first)
    end = min(int(last), length - 1) if last else length - 1
    if start > end:
        raise ValueError("Range outside content")
    return start, end
