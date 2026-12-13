"""Validate binary FBX record boundaries before passing compressed data to Three.js."""

import struct
import zlib

MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"
ARRAY_WIDTH = {ord(k): v for k, v in zip("fdilbc", (4, 8, 4, 8, 1, 1))}
SCALAR_WIDTH = {ord(k): v for k, v in zip("YCIFDL", (2, 1, 4, 4, 8, 8))}


def validate_fbx(data: bytes, collect=None) -> None:
    if not data.startswith(MAGIC) or len(data) < 27:
        raise ValueError("Binary FBX required")
    version = struct.unpack_from("<I", data, 23)[0]
    if not 7000 <= version <= 7800:
        raise ValueError("Unsupported FBX version")
    header = struct.Struct("<QQQB" if version >= 7500 else "<IIIB")
    budget = 32 * 1024 * 1024
    records = 0

    def walk(position, boundary, depth, parent=b""):
        nonlocal budget, records
        if depth > 48:
            raise ValueError("FBX nesting limit")
        while position + header.size <= boundary:
            end, count, length, name = header.unpack_from(data, position)
            position += header.size
            if end == 0:
                return
            records += 1
            props_end = position + name + length
            if props_end > end or end > boundary or records > 100_000 or count > length:
                raise ValueError("Invalid FBX record")
            node = data[position:position + name]
            position += name
            for _ in range(count):
                if position >= props_end:
                    raise ValueError("Invalid FBX property")
                kind = data[position]
                position += 1
                if kind in SCALAR_WIDTH:
                    position += SCALAR_WIDTH[kind]
                elif kind in (ord("S"), ord("R")) and position + 4 <= props_end:
                    position += 4 + struct.unpack_from("<I", data, position)[0]
                elif kind in ARRAY_WIDTH and position + 12 <= props_end:
                    entries, encoding, encoded = struct.unpack_from("<III", data, position)
                    position += 12
                    decoded = entries * ARRAY_WIDTH[kind]
                    budget -= decoded
                    if budget < 0 or position + encoded > props_end or encoding not in (0, 1):
                        raise ValueError("FBX array exceeds preview limits")
                    if encoding:
                        inflater = zlib.decompressobj()
                        try:
                            result = inflater.decompress(data[position:position + encoded], decoded + 1)
                        except zlib.error:
                            raise ValueError("Malformed FBX array") from None
                        if len(result) != decoded or not inflater.eof or inflater.unused_data:
                            raise ValueError("Invalid FBX compression")
                    elif encoded != decoded:
                        raise ValueError("Invalid FBX array size")
                    if collect is not None and parent == b"Geometry" and node in {b"Vertices", b"PolygonVertexIndex"}:
                        collect(node, kind, entries, result if encoding else data[position:position + encoded])
                    position += encoded
                else:
                    raise ValueError("Unsupported FBX property")
            if position != props_end:
                raise ValueError("Incorrect FBX property length")
            if position < end:
                walk(position, end, depth + 1, node)
            position = end

    walk(27, len(data), 0)
    if not records:
        raise ValueError("No FBX records")
