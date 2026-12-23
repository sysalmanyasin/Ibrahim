"""The app icon, drawn in code so the repository holds no binary files."""
import functools
import struct
import zlib


@functools.lru_cache
def png(size):
    """A light ring with a dot above it on lapis, kept inside the maskable safe area."""
    back, front = bytes((18, 83, 107)), bytes((234, 244, 243))
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            u, v = x / size - 0.5, y / size - 0.5
            ring = 0.11 <= (u * u + (v - 0.07) ** 2) ** 0.5 <= 0.19
            dot = (u * u + (v + 0.22) ** 2) ** 0.5 <= 0.055
            rows += front if ring or dot else back

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b""))
