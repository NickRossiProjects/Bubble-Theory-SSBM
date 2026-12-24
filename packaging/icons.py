"""Draws both programs' icons: python packaging/icons.py (needs PySide6 and Pillow)."""
import io
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image
from PySide6 import QtCore, QtGui, QtSvg

HERE = Path(__file__).resolve().parent
INK = "#4a1236"
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)

DEFS = """<defs>
<radialGradient id="gum" cx=".36" cy=".3" r=".78"><stop offset="0" stop-color="#ffc4e4"/><stop offset=".5" stop-color="#ff86c6"/>
<stop offset="1" stop-color="#f0479f"/></radialGradient>
<linearGradient id="skin" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8ff0d3"/><stop offset="1" stop-color="#3fc3a4"/></linearGradient>
</defs>"""

# A round little creature, cheeks puffed, blowing the bubble.
FACE = f"""<g stroke="{INK}" stroke-width="17" stroke-linejoin="round" stroke-linecap="round">
<path d="M206 112 C190 44 214 18 244 26 C268 34 278 58 276 88Z" fill="#53d3b4"/>
<path d="M380 84 C386 36 418 20 444 38 C466 56 462 92 440 120Z" fill="#53d3b4"/>
<path d="M322 66 C432 66 498 146 498 258 C498 372 424 446 322 446 C220 446 146 372 146 258 C146 146 212 66 322 66Z" fill="url(#skin)"/>
<path d="M264 186 C276 160 308 160 320 186" fill="none"/><path d="M390 186 C402 160 434 160 446 186" fill="none"/></g>
<ellipse cx="444" cy="252" rx="30" ry="20" fill="#ff9fc4" opacity=".85"/>"""

SHINE = """<path d="M118 178 C130 128 160 98 206 84" fill="none" stroke="#fff" stroke-width="{0}" stroke-linecap="round"/>
<circle cx="113" cy="226" r="{1}" fill="#fff"/>"""
SHADE = '<path d="M392 236 C388 300 344 350 280 364" fill="none" stroke="#d12f88" stroke-width="17" stroke-linecap="round" opacity=".55"/>'


def bars(small):
    """The Analyzer's bubble has a little chart in it."""
    out, wide = "", 56 if small else 50
    for i, (tall, colour) in enumerate(((78, "#ffe14d"), (150, "#ffffff"), (112, "#6fd0ff"))):
        out += (f'<rect x="{166 + i * 66 - (3 if small else 0)}" y="{306 - tall}" width="{wide}" height="{tall}" rx="12" '
                f'fill="{colour}" stroke="{INK}" stroke-width="{18 if small else 13}"/>')
    return out


def picture(chart, size):
    small = size <= 32                   # tiny icons: only the bubble, bolder and filling the square
    line = 34 if size <= 24 else 28 if small else 23
    bubble = (f'<circle cx="256" cy="212" r="188" fill="url(#gum)" stroke="{INK}" stroke-width="{line}"/>'
              + ("" if small else SHADE) + SHINE.format(*((40, 0) if small else (27, 14))) + (bars(small) if chart else ""))
    box = "46 2 420 420" if small else "0 0 512 512"
    # Over the mouth, and in front of the face.
    placed = bubble if small else f'{FACE}<g transform="translate(-12 168) scale(.76)">{bubble}</g>'
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">{DEFS}{placed}</svg>'
    image = QtGui.QImage(size * 4, size * 4, QtGui.QImage.Format_ARGB32)
    image.fill(0)
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.Antialiasing)
    QtSvg.QSvgRenderer(QtCore.QByteArray(svg.encode())).render(painter)
    painter.end()
    data = QtCore.QBuffer()
    data.open(QtCore.QIODevice.WriteOnly)
    image.save(data, "PNG")
    return Image.open(io.BytesIO(bytes(data.data()))).convert("RGBA").resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    app = QtGui.QGuiApplication([])
    for name, chart in (("overlay", False), ("analyzer", True)):
        pictures = [picture(chart, n) for n in SIZES]
        pictures[-1].save(HERE / f"{name}.png")
        pictures[-1].save(HERE / f"{name}.ico", sizes=[(n, n) for n in SIZES], append_images=pictures[:-1])
