"""Genera un ICO Windows con transparencia a partir del SVG de DMSPulse."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QSize, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


def create_icon(svg_path: Path, ico_path: Path, size: int = 256) -> None:
    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise ValueError(f"SVG inválido: {svg_path}")

    image = QImage(QSize(size, size), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()

    png_bytes = QByteArray()
    buffer = QBuffer(png_bytes)
    if not buffer.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(buffer, "PNG"):
        raise OSError("No se pudo rasterizar el icono transparente.")
    png = bytes(png_bytes)

    ico_path.parent.mkdir(parents=True, exist_ok=True)
    entry_offset = 6 + 16
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack(
        "<BBBBHHII",
        0 if size >= 256 else size,
        0 if size >= 256 else size,
        0,
        0,
        1,
        32,
        len(png),
        entry_offset,
    )
    ico_path.write_bytes(header + entry + png)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    svg = root / "resources" / "icons" / "dmspulse.svg"
    ico = root / "resources" / "icons" / "dmspulse.ico"
    create_icon(svg, ico)
    print(f"Icono creado: {ico}")
