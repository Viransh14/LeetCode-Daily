"""Original geometric icon generator for LeetCode Daily (.png, .ico, tray badges)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def render_app_pixmap(size: int = 256, *, badge_color: str | None = None) -> QPixmap:
    """Render an original dark rounded-square icon with stylized orange code brackets + check."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    pad = size * 0.06
    rect = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)
    radius = size * 0.22

    # Base rounded card
    bg = QPainterPath()
    bg.addRoundedRect(rect, radius, radius)
    p.fillPath(bg, QColor("#141414"))

    border_pen = QPen(QColor("#303030"), max(1.0, size * 0.03))
    p.setPen(border_pen)
    p.drawPath(bg)

    # Subtle top-right amber accent arc / chevron representing daily coding target
    stroke_w = max(2.0, size * 0.085)
    amber_pen = QPen(
        QColor("#FFA116"),
        stroke_w,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    p.setPen(amber_pen)

    # Left angle bracket "<"
    bracket = QPainterPath()
    bracket.moveTo(size * 0.44, size * 0.30)
    bracket.lineTo(size * 0.26, size * 0.50)
    bracket.lineTo(size * 0.44, size * 0.70)
    p.drawPath(bracket)

    # Right checkmark stroke suggesting "accepted daily"
    check_color = QColor(badge_color) if badge_color else QColor("#2CBB5D")
    check_pen = QPen(
        check_color,
        stroke_w,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    p.setPen(check_pen)
    check = QPainterPath()
    check.moveTo(size * 0.51, size * 0.53)
    check.lineTo(size * 0.62, size * 0.65)
    check.lineTo(size * 0.77, size * 0.37)
    p.drawPath(check)

    # Optional status dot badge in bottom-right for system tray states
    if badge_color is not None:
        dot_r = size * 0.16
        dot_center = QPointF(size * 0.80, size * 0.80)
        p.setPen(QPen(QColor("#0D0D0D"), max(1.0, size * 0.045)))
        p.setBrush(QColor(badge_color))
        p.drawEllipse(dot_center, dot_r, dot_r)

    p.end()
    return pix


def build_app_icon(*, badge_color: str | None = None) -> QIcon:
    """Build a multi-resolution QIcon for window titlebars and system tray."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(render_app_pixmap(sz, badge_color=badge_color))
    return icon


def generate_asset_icons(assets_dir: Path) -> tuple[Path, Path]:
    """Write icon.png (256x256) and multi-size icon.ico for Windows packaging."""
    import struct

    from PySide6.QtCore import QBuffer, QIODevice

    assets_dir = Path(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)

    png_path = assets_dir / "icon.png"
    ico_path = assets_dir / "icon.ico"

    if not render_app_pixmap(256).save(str(png_path), "PNG"):
        raise OSError(f"Failed to write icon PNG: {png_path}")

    # Build a valid multi-resolution PNG-embedded ICO file with no extra dependencies
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images: list[tuple[int, bytes]] = []
    for sz in sizes:
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        if not render_app_pixmap(sz).save(buf, "PNG"):
            raise OSError(f"Failed to encode {sz}x{sz} icon frame for ICO.")
        images.append((sz, bytes(buf.data())))

    header = struct.pack("<HHH", 0, 1, len(images))
    entries = bytearray()
    payload = bytearray()
    offset = 6 + 16 * len(images)
    for sz, data in images:
        dim = 0 if sz >= 256 else sz
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        payload += data
        offset += len(data)

    ico_path.write_bytes(header + bytes(entries) + bytes(payload))
    return png_path, ico_path
