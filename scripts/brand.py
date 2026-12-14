"""Draw the VTherm Fine-Grained Demand mark: the icons and logos of the integration's ``brand/``
folder, their SVG sources, the README banners and a preview sheet.

The mark: a flame of horizontal bars, cut by the decision line — below it the boiler heats
(colour), above it it does not (grey). The owner chose it on 2026-12-14.

Usage: ``scripts/env.sh python scripts/brand.py <output folder>``; then copy the PNGs into
``custom_components/vtherm_fine_grained_demand/brand/`` and the banners and SVGs into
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


def _mix(a: str, b: str, f: float) -> str:
    ca = [int(a[i : i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * f):02X}" for x, y in zip(ca, cb, strict=True))


# Eight shades below the line: amber at the top, through orange, to red at the bottom.
FLAME = [_mix("#FDB022", "#F97316", i / 4) for i in range(4)] + [
    _mix("#F97316", "#DC3F2B", i / 3) for i in range(4)
]
THEMES = {
    "light": {
        "grey": "#8C95A6",
        "line": "#1F2937",
        "a": "#E8620F",
        "b": "#2563EB",
        "tag": "#4B5563",
        "bg": "#F3F4F6",
    },
    "dark": {
        "grey": "#B7BFCD",
        "line": "#F9FAFB",
        "a": "#FB8A2E",
        "b": "#60A5FA",
        "tag": "#C9CED8",
        "bg": "#111827",
    },
}

# The mark in a 256-unit space: 11 bars, 13 high, every 19; centred on x = 128.
H = 13
# (y top, width, colour, x shift): the tip leans a little, as a flame does.
BARS = [
    (24, 22, "grey", 10),
    (43, 40, "grey", 7),
    (62, 58, "grey", 3),  # above the decision: no heat
    (97, 72, 0, 0),
    (116, 94, 1, 0),
    (135, 112, 2, 0),
    (154, 126, 3, 0),  # below it: heat
    (173, 134, 4, 0),
    (192, 130, 5, 0),
    (211, 114, 6, 0),
    (230, 84, 7, 0),
]
LINE_Y, LINE_T = 86, 9  # in the middle of the gap 75..97
LINE_X0, LINE_X1 = 30, 204
TRI = [(202, LINE_Y), (222, LINE_Y - 11), (222, LINE_Y + 11)]  # the marker, pointing at the flame


def shapes(theme: dict[str, str]) -> list[tuple]:
    out: list[tuple] = []
    for y, w, c, shift in BARS:
        color = theme["grey"] if c == "grey" else FLAME[c]
        cx = 128 + shift
        out.append(("rect", cx - w / 2, y, cx + w / 2, y + H, H / 2, color))
    out.append(
        (
            "rect",
            LINE_X0,
            LINE_Y - LINE_T / 2,
            LINE_X1,
            LINE_Y + LINE_T / 2,
            LINE_T / 2,
            theme["line"],
        )
    )
    out.append(("poly", TRI, theme["line"]))
    return out


BOX = (27, 22, 226, 245)  # the mark's extent, trimmed


def svg_mark(theme: dict[str, str], dx: float = 0, dy: float = 0) -> str:
    parts = []
    for s in shapes(theme):
        if s[0] == "rect":
            _, x0, y0, x1, y1, r, c = s
            parts.append(
                f'<rect x="{x0 + dx:g}" y="{y0 + dy:g}" width="{x1 - x0:g}" '
                f'height="{y1 - y0:g}" rx="{r:g}" fill="{c}"/>'
            )
        else:
            _, pts, c = s
            p = " ".join(f"{x + dx:g},{y + dy:g}" for x, y in pts)
            parts.append(
                f'<polygon points="{p}" fill="{c}" stroke="{c}" stroke-width="4" '
                'stroke-linejoin="round"/>'
            )
    return "\n  ".join(parts)


def draw_mark(img: Image.Image, theme: dict[str, str], scale: float, ox: float, oy: float) -> None:
    d = ImageDraw.Draw(img)
    for s in shapes(theme):
        if s[0] == "rect":
            _, x0, y0, x1, y1, r, c = s
            d.rounded_rectangle(
                [ox + x0 * scale, oy + y0 * scale, ox + x1 * scale, oy + y1 * scale],
                radius=r * scale,
                fill=c,
            )
        else:
            _, pts, c = s
            p = [(ox + x * scale, oy + y * scale) for x, y in pts]
            d.polygon(p, fill=c)
            # rounded corners, as the SVG's round stroke join
            d.line([*p, p[0]], fill=c, width=max(1, round(4 * scale)), joint="curve")
            for x, y in p:
                rr = 2 * scale
                d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=c)


def icon(theme_name: str, size: int) -> Image.Image:
    theme = THEMES[theme_name]
    w, h = BOX[2] - BOX[0], BOX[3] - BOX[1]
    side = max(w, h)
    scale = size * SS / side
    img = Image.new("RGBA", (size * SS, size * SS), (0, 0, 0, 0))
    ox = (side - w) / 2 * scale - BOX[0] * scale
    oy = (side - h) / 2 * scale - BOX[1] * scale
    draw_mark(img, theme, scale, ox, oy)
    return img.resize((size, size), Image.LANCZOS)


def logo(theme_name: str, height: int, tagline: bool = False) -> Image.Image:
    theme = THEMES[theme_name]
    mh = BOX[3] - BOX[1]
    scale = height * SS / mh
    font = ImageFont.truetype(FONT, round(height * SS * 0.30))
    small = ImageFont.truetype(FONT.replace("-Bold", ""), round(height * SS * 0.115))
    a, b = "Fine-Grained ", "Demand"
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    wa = probe.textlength(a, font=font)
    wb = probe.textlength(b, font=font)
    mark_w = (BOX[2] - BOX[0]) * scale
    gap = height * SS * 0.22
    width = int(mark_w + gap + wa + wb + 2)
    img = Image.new("RGBA", (width, height * SS), (0, 0, 0, 0))
    draw_mark(img, theme, scale, -BOX[0] * scale, -BOX[1] * scale)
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
            "Decides when the boiler heats, room by room",
            font=small,
            fill=theme["tag"],
        )
    img = img.resize((round(width / SS), height), Image.LANCZOS)
    return img.crop(img.getbbox())


def write_svgs() -> None:
    w, h = BOX[2] - BOX[0], BOX[3] - BOX[1]
    side = max(w, h)
    for name, theme in THEMES.items():
        dx = (side - w) / 2 - BOX[0]
        dy = (side - h) / 2 - BOX[1]
        (OUT / f"icon-{name}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side:g} {side:g}">\n  '
            f"{svg_mark(theme, dx, dy)}\n</svg>\n",
            encoding="utf-8",
        )


def main() -> None:
    write_svgs()
    for name in THEMES:
        prefix = "" if name == "light" else "dark_"
        icon(name, 256).save(OUT / f"{prefix}icon.png")
        icon(name, 512).save(OUT / f"{prefix}icon@2x.png")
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
            im = icon(name, s * k)
            sheet.alpha_composite(im, (x, top + 70 * k + (256 - s) * k // 2))
            d.text((x, top + 340 * k), f"{s} px", font=lab, fill=fg)
            x += (s + 50) * k
        lg = logo(name, 128 * k)
        sheet.alpha_composite(lg, (x + 20 * k, top + 70 * k))
        bn = logo(name, 128 * k, tagline=True)
        sheet.alpha_composite(bn, (x + 20 * k, top + 240 * k))
        d.text((x + 20 * k, top + 400 * k), "logo i baner z podpisem", font=lab, fill=fg)
        li = icon(name, 40 * k)
        sheet.alpha_composite(li, (40 * k, top + 420 * k))
        d.text((95 * k, top + 428 * k), "VTherm Fine-Grained Demand", font=lab, fill=fg)
    sheet.convert("RGB").save(OUT / "preview.png")
    # the same at true pixel size, as Home Assistant shows it
    small = Image.new("RGBA", (420, 120), THEMES["light"]["bg"])
    dark = Image.new("RGBA", (420, 120), THEMES["dark"]["bg"])
    for img, name in ((small, "light"), (dark, "dark")):
        x = 10
        for s in (96, 48, 24):
            img.alpha_composite(icon(name, s), (x, (120 - s) // 2))
            x += s + 20
    both = Image.new("RGB", (420, 240))
    both.paste(small.convert("RGB"), (0, 0))
    both.paste(dark.convert("RGB"), (0, 120))
    both.save(OUT / "true-size.png")


if __name__ == "__main__":
    main()
