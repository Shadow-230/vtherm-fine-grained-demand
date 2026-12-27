"""Draw the mark of Zone Boiler Demand for Versatile Thermostat: the icons and logos of the
integration's ``brand/`` folder, the icon's SVG, the README banners and a preview sheet.

The mark: a white house on a dark blue rounded square, four rooms, one red, one orange, two grey
blue: some rooms need heat, others do not. The owner chose it on 2026-12-26. It is the same on the
light and the dark theme, so there is one icon; the name beside it has its own colours for each.

Usage: ``scripts/env.sh python scripts/brand.py <output folder>``; then copy the PNGs into
``custom_components/vtherm_zone_boiler_demand/brand/`` and the banners and SVGs into
``docs/images/``. The text uses DejaVu Sans (``FONT``), the font this machine has.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SS = 4  # supersampling


# The colours of the name, the tagline and the preview's ground; the mark has its own.
THEMES = {
    "light": {"a": "#E8620F", "b": "#2563EB", "tag": "#4B5563", "bg": "#F3F4F6"},
    "dark": {"a": "#FB8A2E", "b": "#60A5FA", "tag": "#C9CED8", "bg": "#111827"},
}

# The mark, drawn on a square of 200 units and shown in a 256-unit space.
UNIT = 256 / 200
TILE = (10, 10, 190, 190)
TILE_R, TILE_COLOUR = 44, "#1B3350"
WALL, WALL_T = "#FFFFFF", 11
# The walls: the roof's top, the right eave, then the two rounded corners at the floor.
WALLS = "M100 42L160 90V150Q160 160 150 160H50Q40 160 40 150V90Z"
ROOM_W, ROOM_H, ROOM_R = 32, 28, 7
ROOMS = [  # (x, y, colour)
    (64, 86, "#F03A2E"),
    (104, 86, "#4C6C93"),
    (64, 122, "#4C6C93"),
    (104, 122, "#FF9A1F"),
]
BOX = tuple(v * UNIT for v in TILE)  # the mark's extent, trimmed


def _corner(p0: tuple, p1: tuple, p2: tuple, steps: int = 12) -> list[tuple[float, float]]:
    """The points of a quadratic curve, as the SVG's ``Q``."""
    return [
        tuple(
            (1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c
            for a, b, c in zip(p0, p1, p2, strict=True)
        )
        for t in (i / steps for i in range(steps + 1))
    ]


def _walls() -> list[tuple[float, float]]:
    """``WALLS`` as points, for Pillow."""
    return [
        (100, 42),
        (160, 90),
        *_corner((160, 150), (160, 160), (150, 160)),
        *_corner((50, 160), (40, 160), (40, 150)),
        (40, 90),
    ]


def svg_mark(dx: float = 0, dy: float = 0) -> str:
    x0, y0, x1, y1 = TILE
    parts = [
        f'<g transform="translate({dx:g} {dy:g}) scale({UNIT:g})">',
        f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" rx="{TILE_R}" '
        f'fill="{TILE_COLOUR}"/>',
        f'<path d="{WALLS}" fill="none" stroke="{WALL}" stroke-width="{WALL_T}" '
        'stroke-linejoin="round"/>',
    ]
    parts += [
        f'<rect x="{x}" y="{y}" width="{ROOM_W}" height="{ROOM_H}" rx="{ROOM_R}" fill="{c}"/>'
        for x, y, c in ROOMS
    ]
    return "\n  ".join([*parts, "</g>"])


def draw_mark(img: Image.Image, scale: float, ox: float, oy: float) -> None:
    d = ImageDraw.Draw(img)
    u = scale * UNIT

    def rounded(x0: float, y0: float, x1: float, y1: float, r: float, colour: str) -> None:
        d.rounded_rectangle(
            [ox + x0 * u, oy + y0 * u, ox + x1 * u - 1, oy + y1 * u - 1], r * u, fill=colour
        )

    rounded(*TILE, TILE_R, TILE_COLOUR)
    points = [(ox + x * u, oy + y * u) for x, y in _walls()]
    thick = round(WALL_T * u)
    d.line([*points, points[0]], fill=WALL, width=thick)
    r = (thick - 1) / 2
    for x, y in points:  # round joins, as the SVG's
        d.ellipse([x - r, y - r, x + r, y + r], fill=WALL)
    for x, y, colour in ROOMS:
        rounded(x, y, x + ROOM_W, y + ROOM_H, ROOM_R, colour)


def icon(size: int) -> Image.Image:
    w, h = BOX[2] - BOX[0], BOX[3] - BOX[1]
    side = max(w, h)
    scale = size * SS / side
    img = Image.new("RGBA", (size * SS, size * SS), (0, 0, 0, 0))
    ox = (side - w) / 2 * scale - BOX[0] * scale
    oy = (side - h) / 2 * scale - BOX[1] * scale
    draw_mark(img, scale, ox, oy)
    return img.resize((size, size), Image.LANCZOS)


def logo(theme_name: str, height: int, tagline: bool = False) -> Image.Image:
    theme = THEMES[theme_name]
    mh = BOX[3] - BOX[1]
    scale = height * SS / mh
    font = ImageFont.truetype(FONT, round(height * SS * 0.30))
    small = ImageFont.truetype(FONT.replace("-Bold", ""), round(height * SS * 0.115))
    a, b = "Zone Boiler ", "Demand"
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    wa = probe.textlength(a, font=font)
    wb = probe.textlength(b, font=font)
    mark_w = (BOX[2] - BOX[0]) * scale
    gap = height * SS * 0.22
    width = int(mark_w + gap + wa + wb + 2)
    img = Image.new("RGBA", (width, height * SS), (0, 0, 0, 0))
    draw_mark(img, scale, -BOX[0] * scale, -BOX[1] * scale)
    d = ImageDraw.Draw(img)
    tx = mark_w + gap
    asc, desc = font.getmetrics()
    cy = height * SS / 2 - (height * SS * 0.09 if tagline else 0)
    ty = cy - (asc + desc) / 2 + desc * 0.35
    d.text((tx, ty), a, font=font, fill=theme["a"])
    d.text((tx + wa, ty), b, font=font, fill=theme["b"])
    if tagline:
        d.text(
            (tx + 2 * SS, ty + asc + height * SS * 0.07),
            "Decides when the boiler heats, zone by zone",
            font=small,
            fill=theme["tag"],
        )
    img = img.resize((round(width / SS), height), Image.LANCZOS)
    return img.crop(img.getbbox())


def write_svg() -> None:
    w, h = BOX[2] - BOX[0], BOX[3] - BOX[1]
    (OUT / "icon.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}">\n  '
        f"{svg_mark(-BOX[0], -BOX[1])}\n</svg>\n",
        encoding="utf-8",
    )


def main() -> None:
    write_svg()
    # One icon: Home Assistant shows it on the dark theme too when there is no ``dark_icon.png``.
    icon(256).save(OUT / "icon.png")
    icon(512).save(OUT / "icon@2x.png")
    for name in THEMES:
        prefix = "" if name == "light" else "dark_"
        logo(name, 128).save(OUT / f"{prefix}logo.png")
        logo(name, 256).save(OUT / f"{prefix}logo@2x.png")
        logo(name, 256, tagline=True).save(OUT / f"banner-{name}.png")
    preview()


def preview() -> None:
    k = 2  # the sheet at twice the resolution
    lab = ImageFont.truetype(FONT, 22 * k)
    sizes = [256, 96, 48, 24]
    W = 1500 * k
    sheet = Image.new("RGBA", (W, 1180 * k), "#FFFFFF")
    d = ImageDraw.Draw(sheet)
    for row, name in enumerate(THEMES):
        theme = THEMES[name]
        top = row * 590 * k
        d.rectangle([0, top, W, top + 590 * k], fill=theme["bg"])
        fg = "#111827" if name == "light" else "#F9FAFB"
        d.text(
            (30 * k, top + 20 * k),
            f"{'Jasny' if name == 'light' else 'Ciemny'} motyw – "
            "ikona 256 / 96 / 48 / 24 px (pokazane x2), logo, baner README",
            font=lab,
            fill=fg,
        )
        x = 40 * k
        for s in sizes:
            im = icon(s * k)
            sheet.alpha_composite(im, (x, top + 70 * k + (256 - s) * k // 2))
            d.text((x, top + 340 * k), f"{s} px", font=lab, fill=fg)
            x += (s + 50) * k
        lg = logo(name, 128 * k)
        sheet.alpha_composite(lg, (x + 20 * k, top + 70 * k))
        bn = logo(name, 128 * k, tagline=True)
        sheet.alpha_composite(bn, (x + 20 * k, top + 240 * k))
        d.text((x + 20 * k, top + 400 * k), "logo i baner z podpisem", font=lab, fill=fg)
        li = icon(40 * k)
        sheet.alpha_composite(li, (40 * k, top + 420 * k))
        d.text(
            (95 * k, top + 428 * k),
            "Zone Boiler Demand for Versatile Thermostat",
            font=lab,
            fill=fg,
        )
    sheet.convert("RGB").save(OUT / "preview.png")
    # the same at true pixel size, as Home Assistant shows it
    small = Image.new("RGBA", (420, 120), THEMES["light"]["bg"])
    dark = Image.new("RGBA", (420, 120), THEMES["dark"]["bg"])
    for img in (small, dark):
        x = 10
        for s in (96, 48, 24):
            img.alpha_composite(icon(s), (x, (120 - s) // 2))
            x += s + 20
    both = Image.new("RGB", (420, 240))
    both.paste(small.convert("RGB"), (0, 0))
    both.paste(dark.convert("RGB"), (0, 120))
    both.save(OUT / "true-size.png")


if __name__ == "__main__":
    main()
