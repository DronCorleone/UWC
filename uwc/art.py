"""Small vector illustrations, drawn entirely by Qt at the current display scale."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

ICONS = {
    "mouse": '<rect x="5" y="2" width="14" height="20" rx="7"/><path d="M12 6v4"/>',
    "keyboard": '<rect x="1" y="5" width="22" height="14" rx="3"/><path d="M5 9h.1M9 9h.1M13 9h.1M18 9h.1M5 12h.1M9 12h.1M13 12h.1M18 12h.1M8 15.5h8"/>',
    "gamepad": '<path d="M8 6h8q4 0 5 5l1 6q0 5-6-1H8q-6 6-6 1l1-6q1-5 5-5zM6 11h4m-2-2v4m7-1h.1M18 10h.1"/>',
    "buds": '<path d="M3 9a4 4 0 118 0v9a2 2 0 01-4 0v-5q-4 0-4-4zM21 9a4 4 0 10-8 0v9a2 2 0 004 0v-5q4 0 4-4z"/>',
    "headset": '<path d="M3 15v-3a9 9 0 0118 0v3M5 12h2v8H5q-2 0-2-2v-4q0-2 2-2zM19 12h-2v8h2q2 0 2-2v-4q0-2-2-2z"/>',
    "bluetooth": '<path d="M6 6l12 12-6 4V2l6 4L6 18"/>',
    "device": '<rect x="5" y="2" width="14" height="20" rx="3"/><path d="M11 18h2"/>',
    "refresh": '<path d="M20 5v6h-6M4 19v-6h6M20 11a8 8 0 00-14-4M4 13a8 8 0 0014 4"/>',
}


def icon(kind, color, size=22):
    shape = ICONS.get(kind, ICONS["device"])
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
    <g fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round"
       stroke-linejoin="round">{shape}</g></svg>'''
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.transparent)
    pix.setDevicePixelRatio(2)
    painter = QPainter(pix)
    QSvgRenderer(svg.encode()).render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pix


MOUSE = """
<g transform="translate(200 118) rotate(17)">
 <path d="M-58 -48Q-61 -105 0 -107Q56 -108 56 -48C53 -10 67 22 60 62Q52 106 0 108Q-58 108 -63 62C-67 30 -51 1 -58 -48Z" fill="#070d12" stroke="#556367"/>
 <path d="M-58 59Q-47 104 0 102Q44 101 57 60" fill="none" stroke="#56deb0" stroke-width="2"/>
 <path d="M-62 -14v-26q0 -4 5 -4v30zm0 6h4v23l-5 3z" fill="#435252"/>
 <path d="M-54 -49Q-56 -101 0 -104Q53 -105 52 -48C50 -5 62 12 57 53Q51 96 0 98Q-56 95 -58 56C-63 30 -48 3 -54 -49Z" fill="url(#body)" stroke="#4c5a5f"/>
 <path d="M-51 -23L-12 -7Q0 -3 12 -7L52 -23M0 -104V-6" fill="none" stroke="#090e14" stroke-width="2"/>
 <rect x="-11" y="-89" width="22" height="60" rx="10" fill="#11161b"/>
 <rect x="-7" y="-83" width="14" height="37" rx="7" stroke="#67efbd" stroke-width="2" fill="#202c31"/>
 <path d="M-5 -76h10m-10 5h10m-10 5h10m-10 5h10m-10 5h10" stroke="#506467" stroke-width="2"/>
 <rect x="-6" y="-40" width="12" height="7" rx="3" fill="#40494f"/>
 <path d="M-10 47v5a10 10 0 0020 0v-5M-5 49v3a5 5 0 0010 0v-3" stroke="#76e3bd" stroke-linecap="round" fill="none" stroke-width="2.4"/>
 <circle cy="43" r="2.4" fill="#76e3bd"/>
</g>"""

HEADSET = """
<path d="M123 130V96a77 77 0 01154 0v34" stroke="#0a1014" stroke-width="22" fill="none"/>
<path d="M123 130V96a77 77 0 01154 0v34" stroke="#515d68" stroke-width="13" fill="none"/>
<path d="M133 58q67-82 134 0" fill="none" stroke="#252e36" stroke-width="21" stroke-linecap="round"/>
<path d="M143 165Q121 224 198 211" stroke="#66787f" stroke-width="5" fill="none"/>
<rect x="185" y="204" width="28" height="13" rx="6" fill="#243435"/>
"""
for x, angle in [(138, -15), (262, 15)]:
    HEADSET += f'''<g transform="translate({x} 149) rotate({angle})">
    <rect x="-30" y="-42" width="60" height="84" rx="23" fill="url(#body)" stroke="#576066"/>
    <rect x="-17" y="-30" width="34" height="60" rx="16" fill="#141a20" stroke="#73dcba"/>
    </g>'''

BUDS = """
<rect x="102" y="98" width="196" height="109" rx="44" fill="url(#body)" stroke="#566269"/>
<path d="M103 136h194" stroke="#080f15" stroke-width="3"/>
<rect x="188" y="148" width="24" height="4" rx="2" fill="#64efbc"/>
"""
for x, angle in [(149, -29), (251, 29)]:
    BUDS += f'''<g transform="translate({x} 61) rotate({angle})">
    <ellipse cy="12" rx="20" ry="32" fill="#11161c" stroke="#3b484f"/>
    <rect x="-31" y="-34" width="62" height="61" rx="24" fill="url(#body)" stroke="#738188"/>
    <rect x="-21" y="-24" width="42" height="40" rx="17" fill="#252c33"/>
    <circle cy="-4" r="3" fill="#87e0c3"/></g>'''

def keyboard_shape(keys):
    shape = """<g transform="translate(200 116) rotate(-8) translate(-172 -69)">
    <rect width="344" height="144" rx="14" fill="#0b1014" stroke="#5d696f"/>
    <rect width="344" height="139" rx="14" fill="url(#body)"/>"""
    for row in range(5):
        for col in range(14):
            if row == 4 and 4 <= col <= 8:
                continue
            width = 137 if row == 4 and col == 3 else 22
            lit = row == 0 and 1 <= col <= keys
            color = "#65dab4" if lit else "#353e46"
            x = 11 + 23 * col
            shape += (f'<rect x="{x}" y="{10 + 24*row}" width="{width}" height="22"'
                      f' rx="4" fill="{color}" stroke="#11161c" stroke-width="2"/>')
            if row == 0 and 1 <= col <= 10:
                ink = "#122e2b" if lit else "#b1bfcb"
                shape += (f'<text x="{x+11}" y="25" text-anchor="middle" fill="{ink}" '
                          f'font-size="11">{col % 10}</text>')
    return shape + "</g>"


GAMEPAD = """
<path d="M146 54h108q42 0 54 46l12 66q3 62-63-10H143q-66 72-63 10l12-66q12-46 54-46z" fill="url(#body)" stroke="#63737d"/>
<path d="M121 98h36m-18-18v36" stroke="#151b23" stroke-width="13" stroke-linecap="round"/>
<circle cx="256" cy="108" r="8" fill="#69efbd"/><circle cx="276" cy="88" r="8" fill="#a5b2ca"/>
<circle cx="171" cy="133" r="16" fill="#151a20" stroke="#55646a"/>
<circle cx="225" cy="133" r="16" fill="#151a20" stroke="#55646a"/>"""

SHAPES = {"mouse": MOUSE, "keyboard": keyboard_shape(0), "headset": HEADSET,
          "buds": BUDS, "gamepad": GAMEPAD}


class Artwork(QWidget):
    def __init__(self, kind, keys=0):
        super().__init__()
        self.setMinimumHeight(190)
        self.kind = kind
        shape = keyboard_shape(keys) if kind == "keyboard" and keys else SHAPES.get(kind, "")
        self.renderer = QSvgRenderer(f'''<svg xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 400 232"><defs>
          <linearGradient id="body" x1="0" x2="0.9" y1="0" y2="0.8">
          <stop offset="0" stop-color="#53616a"/><stop offset="0.5" stop-color="#303941"/>
          <stop offset="1" stop-color="#161b22"/></linearGradient>
          </defs>{shape}</svg>'''.encode(), self)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center = self.rect().center()
        radius = min(self.width() / 4, self.height() * 0.48)
        halo = QRadialGradient(center, radius * 1.8)
        halo.setColorAt(0, QColor("#21433f"))
        halo.setColorAt(1, QColor("#12171e"))
        p.fillRect(self.rect(), halo)
        p.setPen(QPen(QColor("#28403f"), 1))
        for scale in (0.82, 1.13, 1.45):
            p.drawEllipse(center, round(radius*scale), round(radius*scale))
        fade = QLinearGradient(0, 0, 0, self.height())
        for stop in (0, 1):
            fade.setColorAt(stop, QColor("#12171e"))
        for stop in (0.18, 0.82):
            fade.setColorAt(stop, QColor(18, 23, 30, 0))
        p.fillRect(self.rect(), fade)
        if self.kind in SHAPES:
            self.renderer.render(p, QRectF(center.x()-radius*1.72, center.y()-radius,
                                           radius*3.44, radius*2))
        else:
            p.drawPixmap(center.x()-50, center.y()-50, icon(self.kind, "#69efbd", 100))
        p.end()
