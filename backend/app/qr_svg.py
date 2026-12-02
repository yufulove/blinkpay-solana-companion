"""Pure-SVG ISO/IEC 18004 QR code renderer for Solana Pay URIs (zero Pillow dependency)."""

from __future__ import annotations

import html
import qrcode
from qrcode.constants import ERROR_CORRECT_M


def render_solana_pay_qr_svg(
    uri: str,
    fg_color: str = "#0F0A1E",
    bg_color: str = "#FFFFFF",
    accent_color: str = "#06B6D4",
) -> str:
    """Generate a crisp, scannable standalone SVG QR code for a Solana Pay URI."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(uri)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    size = len(matrix)

    finder_zones = (
        (3, 3 + 7, 3, 3 + 7),
        (3, 3 + 7, size - 3 - 7, size - 3),
        (size - 3 - 7, size - 3, 3, 3 + 7),
    )

    def is_finder(r: int, c: int) -> bool:
        for r0, r1, c0, c1 in finder_zones:
            if r0 <= r < r1 and c0 <= c < c1:
                return True
        return False

    body_paths: list[str] = []
    finder_paths: list[str] = []

    for r, row in enumerate(matrix):
        for c, cell in enumerate(row):
            if not cell:
                continue
            cmd = f"M{c},{r}h1v1h-1z"
            if is_finder(r, c):
                finder_paths.append(cmd)
            else:
                body_paths.append(cmd)

    safe_bg = html.escape(bg_color, quote=True)
    safe_fg = html.escape(fg_color, quote=True)
    safe_accent = html.escape(accent_color, quote=True)

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'shape-rendering="crispEdges" role="img" aria-label="Solana Pay QR Code">'
        f'<rect width="{size}" height="{size}" rx="2" fill="{safe_bg}"/>'
        f'<path d="{"".join(body_paths)}" fill="{safe_fg}"/>'
        f'<path d="{"".join(finder_paths)}" fill="{safe_accent}"/>'
        f"</svg>"
    )
