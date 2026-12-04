import struct
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
from PySide6.QtGui import QImage  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from create_icon import create_icon  # noqa: E402


def test_icon_contains_transparent_images_at_windows_sizes(tmp_path):
    icon_path = tmp_path / "dmspulse.ico"
    create_icon(ROOT / "resources" / "icons" / "dmspulse.svg", icon_path)
    data = icon_path.read_bytes()
    reserved, image_type, count = struct.unpack_from("<HHH", data)
    assert (reserved, image_type, count) == (0, 1, 7)
    sizes = []
    for index in range(count):
        width, height, _, _, _, _, length, offset = struct.unpack_from(
            "<BBBBHHII", data, 6 + 16 * index
        )
        size = width or 256
        assert (height or 256) == size
        image = QImage.fromData(data[offset:offset + length], "PNG")
        assert not image.isNull()
        assert image.width() == image.height() == size
        assert image.hasAlphaChannel()
        sizes.append(size)
    assert sizes == [16, 24, 32, 48, 64, 128, 256]
