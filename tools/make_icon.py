"""Gera o icone do app (PNG + ICO) sem dependencias externas.

Uso: python tools/make_icon.py
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

SIZE = 256
BG = (31, 111, 235, 255)
FG = (255, 255, 255, 255)
RADIUS = 56

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


def _inside_triangle(px: float, py: float) -> bool:
    ax, ay = 100, 72
    bx, by = 100, 184
    cx, cy = 190, 128

    def sign(x1, y1, x2, y2, x3, y3):
        return (x1 - x3) * (y2 - y3) - (x2 - x3) * (y1 - y3)

    d1 = sign(px, py, ax, ay, bx, by)
    d2 = sign(px, py, bx, by, cx, cy)
    d3 = sign(px, py, cx, cy, ax, ay)
    has_neg = d1 < 0 or d2 < 0 or d3 < 0
    has_pos = d1 > 0 or d2 > 0 or d3 > 0
    return not (has_neg and has_pos)


def _pixels() -> bytes:
    data = bytearray(SIZE * SIZE * 4)
    for y in range(SIZE):
        for x in range(SIZE):
            nearest_x = min(max(x, RADIUS), SIZE - 1 - RADIUS)
            nearest_y = min(max(y, RADIUS), SIZE - 1 - RADIUS)
            dx, dy = x - nearest_x, y - nearest_y
            if dx * dx + dy * dy > RADIUS * RADIUS:
                continue
            color = FG if _inside_triangle(x, y) else BG
            index = (y * SIZE + x) * 4
            data[index : index + 4] = bytes(color)
    return bytes(data)


def _png(width: int, height: int, rgba: bytes) -> bytes:
    raw = b"".join(
        b"\x00" + rgba[y * width * 4 : (y + 1) * width * 4] for y in range(height)
    )

    def chunk(tag: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    png = _png(SIZE, SIZE, _pixels())
    (ASSETS / "icon.png").write_bytes(png)

    # ICO com um unico quadro PNG de 256x256 (suportado desde o Vista).
    entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22)
    ico = struct.pack("<HHH", 0, 1, 1) + entry + png
    (ASSETS / "icon.ico").write_bytes(ico)
    print("Gerado:", ASSETS / "icon.png", "e", ASSETS / "icon.ico")


if __name__ == "__main__":
    main()
