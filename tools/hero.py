"""Compone la imagen de cabecera del README: tu factura, las ofertas y su explicación.

No es código del paquete. Escribe docs/hero.svg y lo rasteriza a docs/hero.png con
un Chromium headless (el README enseña el PNG: GitHub muestra los SVG con `<img>`,
sin cargar fuentes). Necesita las fuentes Inter y DejaVu Sans Mono, y Pillow para
recortar la captura.

La lámina es de la misma familia que las de los otros repos (marco de plano, marcas
de zona, cajetín). Las comercializadoras y los importes son de ejemplo: el resultado
real cambia con la CNMC, así que en la imagen no va ningún nombre ni precio real.

Uso, desde la raíz del repo:

    make hero
    CHROMIUM=/ruta/a/chrome make hero
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
OUT_SVG = ROOT / "docs" / "hero.svg"
OUT_PNG = ROOT / "docs" / "hero.png"
LOGO_SVG = ROOT / "docs" / "logo.svg"

#: El tamaño de la vista previa social de GitHub; el README la escala a su columna.
W, H = 1280, 640

GROUND = "#0f1d27"
GRID = "#16293a"
INK = "#eef2f5"
DIM = "#8ea3b4"
FRAME = "#4d6577"
PANEL = "#152836"
AMBER = "#f2b632"  # luz
BLUE = "#5aa9e6"  # gas
SANS = "Inter, 'DejaVu Sans', sans-serif"
DISPLAY = "'Inter Display', Inter, sans-serif"
MONO = "'DejaVu Sans Mono', monospace"


def text(
    x: float,
    y: float,
    s: str,
    *,
    size: float,
    fill: str = INK,
    family: str = SANS,
    weight: int = 400,
    anchor: str = "start",
    spacing: float = 0,
    italic: bool = False,
) -> str:
    style = ' font-style="italic"' if italic else ""
    return (
        f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}" '
        f'letter-spacing="{spacing}"{style} xml:space="preserve">{escape(s)}</text>'
    )


def sheet() -> list[str]:
    """Grid, border with zone marks, registration marks — the family's drafting sheet."""
    out = [f'<rect width="{W}" height="{H}" fill="{GROUND}"/>']
    for x in range(0, W, 20):
        width = 0.9 if x % 100 == 0 else 0.4
        out.append(
            f'<line x1="{x}" y1="0" x2="{x}" y2="{H}" stroke="{GRID}" stroke-width="{width}"/>'
        )
    for y in range(0, H, 20):
        width = 0.9 if y % 100 == 0 else 0.4
        out.append(
            f'<line x1="0" y1="{y}" x2="{W}" y2="{y}" stroke="{GRID}" stroke-width="{width}"/>'
        )
    out.append(
        f'<rect x="16" y="16" width="{W - 32}" height="{H - 32}" fill="none" stroke="{GRID}"/>'
    )
    out.append(
        f'<rect x="30" y="30" width="{W - 60}" height="{H - 60}" fill="none" '
        f'stroke="{FRAME}" stroke-width="1.5"/>'
    )
    zw = (W - 60) / 8
    for i in range(8):
        x = 30 + zw * i
        if i:
            out.append(f'<line x1="{x}" y1="16" x2="{x}" y2="30" stroke="{FRAME}"/>')
            out.append(f'<line x1="{x}" y1="{H - 30}" x2="{x}" y2="{H - 16}" stroke="{FRAME}"/>')
        for y in (27, H - 19):
            out.append(
                text(x + zw / 2, y, str(8 - i), size=9, fill=DIM, family=MONO, anchor="middle")
            )
    zh = (H - 60) / 4
    for i in range(4):
        y = 30 + zh * i
        if i:
            out.append(f'<line x1="16" y1="{y}" x2="30" y2="{y}" stroke="{FRAME}"/>')
            out.append(f'<line x1="{W - 30}" y1="{y}" x2="{W - 16}" y2="{y}" stroke="{FRAME}"/>')
        for x in (23, W - 23):
            out.append(
                text(x, y + zh / 2 + 3, "ABCD"[i], size=9, fill=DIM, family=MONO, anchor="middle")
            )
    for cx, cy in ((48, 48), (48, H - 48)):
        out += [
            f'<circle cx="{cx}" cy="{cy}" r="7" fill="none" stroke="{AMBER}"/>',
            f'<line x1="{cx - 11}" y1="{cy}" x2="{cx + 11}" y2="{cy}" stroke="{AMBER}"/>',
            f'<line x1="{cx}" y1="{cy - 11}" x2="{cx}" y2="{cy + 11}" stroke="{AMBER}"/>',
        ]
    return out


#: One rule in every hero: the logo tile is 0.95 x the wordmark's font size, centred on
#: its capital band (baseline to cap height, 0.727 em), with a quarter-em gap before it.
WORD_SIZE, WORD_BASE, LOGO_X = 70, 122, 64
LOGO_SIZE = round(0.95 * WORD_SIZE)
LOGO_Y = round(WORD_BASE - 0.727 * WORD_SIZE / 2 - LOGO_SIZE / 2)
TEXT_X = LOGO_X + LOGO_SIZE + round(0.25 * WORD_SIZE)


def logo() -> list[str]:
    """docs/logo.svg nested inline, so the hero stays generated from repo source."""
    inner = LOGO_SVG.read_text()
    inner = inner[inner.index("<svg") :].strip()
    inner = inner.replace(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">', "", 1
    ).removesuffix("</svg>")
    return [
        f'<svg x="{LOGO_X}" y="{LOGO_Y}" width="{LOGO_SIZE}" height="{LOGO_SIZE}" '
        f'viewBox="0 0 64 64">{inner}</svg>',
        f'<rect x="{LOGO_X}" y="{LOGO_Y}" width="{LOGO_SIZE}" height="{LOGO_SIZE}" '
        f'rx="{LOGO_SIZE * 14 / 64}" fill="none" stroke="{FRAME}" stroke-width="1.2"/>',
    ]


def wordmark() -> list[str]:
    return [
        f'<text x="{TEXT_X}" y="{WORD_BASE}" font-family="{DISPLAY}" '
        f'font-size="{WORD_SIZE}" font-weight="800" '
        f'letter-spacing="-2"><tspan fill="{INK}">comparador-</tspan>'
        f'<tspan fill="{AMBER}">luz</tspan><tspan fill="{INK}">-</tspan>'
        f'<tspan fill="{BLUE}">gas</tspan></text>',
        text(
            LOGO_X + 4,
            164,
            "El comparador oficial de la CNMC, dentro de tu IA.",
            size=25,
            fill="#c9d4dd",
        ),
        text(
            LOGO_X + 4,
            192,
            "Dale tu factura y te dice qué tarifa de luz o de gas te conviene, y por qué.",
            size=15,
            fill=DIM,
        ),
    ]


def title_block() -> list[str]:
    x, y, w, h = 842, 62, 376, 64
    half = w / 2 - 20
    cells = [(0.0, "FUENTE", "CNMC, oficial"), (half, "USO", "IA · CLI · Python")]
    out = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{GROUND}" stroke="{FRAME}" '
        f'stroke-width="1.2"/>',
        f'<line x1="{x}" y1="{y + h / 2 + 4}" x2="{x + w}" y2="{y + h / 2 + 4}" stroke="{FRAME}"/>',
        f'<line x1="{x + half}" y1="{y + h / 2 + 4}" x2="{x + half}" y2="{y + h}" '
        f'stroke="{FRAME}"/>',
        text(x + 10, y + 14, "PROYECTO", size=8, fill=DIM, family=MONO, spacing=1.5),
        text(x + 10, y + 30, "comparador-luz-gas", size=14, weight=700, family=MONO),
    ]
    for cx, label, value in cells:
        out.append(text(x + cx + 10, y + 47, label, size=8, fill=DIM, family=MONO, spacing=1.5))
        out.append(
            text(x + cx + 10, y + 61, value, size=11, family=MONO, fill=AMBER if cx else INK)
        )
    return out


def caption(x: float, y: float, s: str, colour: str = AMBER) -> str:
    return text(x, y, s, size=10, fill=colour, family=MONO, spacing=2)


def arrow(x1: float, x2: float, y: float) -> list[str]:
    return [
        f'<line x1="{x1}" y1="{y}" x2="{x2 - 6}" y2="{y}" stroke="{AMBER}" '
        f'stroke-width="1.6" stroke-dasharray="5 3"/>',
        f'<path d="M{x2 - 9},{y - 6} L{x2},{y} L{x2 - 9},{y + 6}" fill="none" '
        f'stroke="{AMBER}" stroke-width="1.6"/>',
    ]


def qr(x: float, y: float, size: float) -> list[str]:
    """A QR-like glyph: three finder squares and a fixed scatter of modules."""
    n, out = 17, []
    m = size / n
    out.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" fill="{INK}" rx="2"/>')
    for fx, fy in ((0, 0), (n - 5, 0), (0, n - 5)):
        out += [
            f'<rect x="{x + (fx + 0.5) * m}" y="{y + (fy + 0.5) * m}" width="{4 * m}" '
            f'height="{4 * m}" fill="none" stroke="{GROUND}" stroke-width="{m}"/>',
            f'<rect x="{x + (fx + 1.75) * m}" y="{y + (fy + 1.75) * m}" width="{1.5 * m}" '
            f'height="{1.5 * m}" fill="{GROUND}"/>',
        ]
    for i in range(n):
        for j in range(n):
            finder = (i < 6 and j < 6) or (i > n - 7 and j < 6) or (i < 6 and j > n - 7)
            if not finder and (i * 31 + j * 17 + i * j) % 3 == 0:
                out.append(
                    f'<rect x="{x + i * m}" y="{y + j * m}" width="{m}" height="{m}" '
                    f'fill="{GROUND}"/>'
                )
    return out


def ask() -> list[str]:
    """What the user does: ask, with the bill attached."""
    x, y, w = 64, 270, 296
    out = [
        caption(x, y - 14, "1 · DALE TU FACTURA"),
        f'<rect x="{x}" y="{y}" width="{w}" height="124" rx="16" fill="{PANEL}" '
        f'stroke="{AMBER}" stroke-width="1.4"/>',
        f'<rect x="{x + 16}" y="{y + 16}" width="148" height="34" rx="8" fill="{GROUND}" '
        f'stroke="{FRAME}"/>',
        text(x + 30, y + 38, "factura.pdf", size=14, weight=700, family=MONO, fill=AMBER),
        text(x + 16, y + 80, "¿Qué tarifa de luz", size=20, weight=700),
        text(x + 16, y + 106, "me conviene?", size=20, weight=700),
    ]
    out += qr(x, y + 148, 70)
    out += [
        text(x + 86, y + 178, "Lee el QR de la factura.", size=14),
        text(x + 86, y + 200, "Sin factura, basta tu código", size=13, fill=DIM),
        text(x + 86, y + 217, "postal y tu consumo.", size=13, fill=DIM),
    ]
    return out


#: Example offers: placeholder suppliers and illustrative yearly costs, cheapest first.
OFFERS = [("Compañía A", 590), ("Compañía B", 612), ("Compañía C", 637)]
OFFERS += [("Compañía D", 664), ("Compañía E", 701)]


def offers() -> list[str]:
    """Bars show what each offer costs over the cheapest, so their lengths differ honestly."""
    x, y = 424, 270
    out = [caption(x, y - 14, "2 · LAS OFERTAS DE HOY, POR PRECIO")]
    lo, hi = OFFERS[0][1], OFFERS[-1][1]
    for i, (name, euros) in enumerate(OFFERS):
        cy = y + i * 44
        extra = euros - lo
        bar = extra / (hi - lo) * 96
        out += [
            text(x, cy + 24, name, size=15, fill=INK if i == 0 else "#c9d4dd"),
            text(x + 172, cy + 24, f"{euros} €", size=15, family=MONO, anchor="end"),
        ]
        if i == 0:
            out.append(text(x + 192, cy + 24, "la más barata", size=15, weight=700, fill=AMBER))
            continue
        out += [
            f'<rect x="{x + 192}" y="{cy + 8}" width="{bar:.1f}" height="22" rx="4" '
            f'fill="{BLUE}"/>',
            text(x + 200 + bar, cy + 24, f"+{extra} €", size=14, weight=700),
        ]
    return out


#: What the analysis says about an offer, as in the README example.
NOTES = [
    ("Compañía B", "La más barata a 3 años.", "Solo para clientes nuevos."),
    ("Compañía C", "Tiene permanencia.", "Si te vas antes, pagas penalización."),
    ("Las que faltan", "Te avisa de qué compañías", "grandes no están en la CNMC."),
]


def notes() -> list[str]:
    x, y, w = 846, 270, 372
    out = [caption(x, y - 14, "3 · Y TE EXPLICA CADA UNA")]
    for i, (name, one, two) in enumerate(NOTES):
        cy = y + i * 78
        out += [
            f'<rect x="{x}" y="{cy}" width="{w}" height="66" rx="8" fill="{PANEL}" '
            f'stroke="{FRAME}" stroke-width="0.8"/>',
            text(x + 14, cy + 38, name, size=15, weight=700, fill=AMBER),
            text(x + 134, cy + 28, one, size=13.5),
            text(x + 134, cy + 48, two, size=13.5, fill="#c9d4dd"),
        ]
    return out


def strip() -> list[str]:
    # Clear of the claude-arsenal badge on the frame's bottom edge.
    x, y = 64, 544
    items = [
        ("datos oficiales", "lo que publica hoy la CNMC"),
        ("luz, gas o ambas", "con o sin permanencia"),
        ("MCP, CLI o Python", "para cualquier agente de IA"),
    ]
    out, w, gap = [], 372, 13
    for i, (name, sub) in enumerate(items):
        cx = x + i * (w + gap)
        out += [
            f'<rect x="{cx}" y="{y}" width="{w}" height="40" rx="4" fill="{PANEL}" '
            f'stroke="{FRAME}" stroke-width="0.8"/>',
            f'<rect x="{cx}" y="{y}" width="4" height="40" rx="2" fill="{BLUE}"/>',
            text(cx + 16, y + 25, name, size=12.5, weight=700, family=MONO, fill=BLUE),
            text(cx + 16 + len(name) * 7.6 + 10, y + 25, sub, size=12, fill="#c9d4dd"),
        ]
    return out


#: claude-arsenal's own logo, for the "built with" stamp on the frame.
ARSENAL_LOGO = ROOT / "docs" / "claude-arsenal-logo.svg"
#: claude-arsenal's orange (#c4623f), lifted a step so it reads on the dark ground.
ARSENAL = "#e07a45"
#: DejaVu Sans Mono's advance, in em.
MONO_EM = 0.602


def width(s: str, size: float, face: str) -> float:
    """Advance of `s` in an installed face (an fc-match pattern)."""
    from PIL import ImageFont  # type: ignore[import-not-found, unused-ignore]

    path = subprocess.run(
        ["fc-match", "-f", "%{file}", face], capture_output=True, text=True, check=True
    ).stdout
    return float(ImageFont.truetype(path, 100).getlength(s)) * size / 100


def powered_by() -> list[str]:
    """A "built with" badge for claude-arsenal, set on the frame's bottom edge at the right."""
    src = ARSENAL_LOGO.read_text().strip()
    inner = src[src.index(">") + 1 : src.rindex("</svg>")]
    lead, name, url = "built with", "claude-arsenal", "github.com/nuncaeslupus/claude-arsenal"
    tile, pad, gap = 22, 8, 8
    lead_w = width(lead, 12, "Inter")
    name_w = width(name, 15, "Inter:bold")
    url_w = len(url) * 10 * MONO_EM
    total = pad + tile + gap + lead_w + 6 + name_w + 12 + url_w + pad + 6
    right, cy = W - 30 - 24, H - 30
    x = right - total
    tx = x + pad + tile + gap
    return [
        f'<rect x="{x:.1f}" y="{cy - 16}" width="{total:.1f}" height="32" rx="16" '
        f'fill="{GROUND}" stroke="{ARSENAL}" stroke-width="1.5"/>',
        f'<svg x="{x + pad:.1f}" y="{cy - tile / 2}" width="{tile}" height="{tile}" '
        f'viewBox="0 0 64 64">{inner}</svg>',
        text(round(tx, 1), cy + 4.3, lead, size=12, fill=DIM),
        text(round(tx + lead_w + 6, 1), cy + 5.3, name, size=15, fill=ARSENAL, weight=700),
        text(
            round(tx + lead_w + 6 + name_w + 12, 1), cy + 3.6, url, size=10, fill=DIM, family=MONO
        ),
    ]


def svg() -> str:
    parts = sheet() + logo() + wordmark() + title_block() + ask() + offers() + notes() + strip()
    parts += powered_by()
    parts += arrow(372, 412, 332) + arrow(788, 834, 332)
    body = "\n  ".join(parts)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}">\n  {body}\n</svg>\n'
    )


def chromium() -> str:
    for candidate in (
        os.environ.get("CHROMIUM"),
        "/opt/pw-browsers/chromium",
        shutil.which("chromium"),
        shutil.which("google-chrome"),
    ):
        if candidate and Path(candidate).exists():
            return candidate
    sys.exit("hero: no Chromium found; set CHROMIUM=/path/to/chrome")


def main() -> None:
    OUT_SVG.write_text(svg())
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "hero.html"
        page.write_text(f'<html><body style="margin:0;overflow:hidden">{svg()}</body></html>')
        subprocess.run(
            [
                chromium(),
                "--headless=new",
                "--no-sandbox",
                "--hide-scrollbars",
                "--force-device-scale-factor=2",
                f"--window-size={W},{H + 200}",
                f"--screenshot={OUT_PNG}",
                page.as_uri(),
            ],
            check=True,
            capture_output=True,
        )
    # Headless Chromium's viewport is shorter than its window: shoot tall, then crop.
    from PIL import Image  # type: ignore[import-not-found, unused-ignore]

    with Image.open(OUT_PNG) as shot:
        shot.crop((0, 0, W * 2, H * 2)).save(OUT_PNG, optimize=True)
    print(f"wrote {OUT_SVG.relative_to(ROOT)} and {OUT_PNG.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
