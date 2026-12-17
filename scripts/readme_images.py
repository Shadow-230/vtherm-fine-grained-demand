"""Draw the README's two diagrams as SVG, light and dark, English and Polish.

- ``problem-<lang>-<theme>.svg``: one house-wide threshold against zone by zone;
- ``how-<lang>-<theme>.svg``: where the plugin sits between the zones, VT and the boiler.

Usage: ``scripts/env.sh python scripts/readme_images.py docs/images``. They show the idea only,
nothing of the decision logic (plan-0.1: not published before it is built).
"""

from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape

from brand import THEMES as MARK_THEMES
from brand import svg_mark

COLOURS = {
    "light": {
        "text": "#1F2937",
        "muted": "#4B5563",
        "line": "#9CA3AF",
        "card": "#FFFFFF",
        "card_stroke": "#D1D5DB",
        "warm": "#E5E7EB",
        "cold": "#F97316",
        "faint": "#FDBA8C",
        "off": "#9CA3AF",
        "burn": "#F97316",
        "track": "#E5E7EB",
        "good": "#15803D",
        "bad": "#B91C1C",
    },
    "dark": {
        "text": "#F3F4F6",
        "muted": "#C9CED8",
        "line": "#6B7280",
        "card": "#1F2937",
        "card_stroke": "#374151",
        "warm": "#374151",
        "cold": "#FB923C",
        "faint": "#9A4A1E",
        "off": "#6B7280",
        "burn": "#FB923C",
        "track": "#374151",
        "good": "#4ADE80",
        "bad": "#F87171",
    },
}

TEXT = {
    "en": {
        "high": "One high threshold",
        "low": "One low threshold",
        "zone": "Zone by zone",
        "high_note": ["A small zone alone", "never starts the boiler."],
        "low_note": ["Every short call starts it:", "many short burns."],
        "zone_note": [
            "The aim: every zone that",
            "needs heat gets it, and",
            "no burn with valves shut.",
        ],
        "hour": "one hour of burns",
        "zones": (["Zones"], ["Versatile Thermostat", "thermostats"]),
        "plugin": (["VTherm Fine-Grained", "Demand"], ["decides: heat or not"]),
        "vt": (["Versatile Thermostat", "central boiler"], ["sends the commands"]),
        "boiler": (["Boiler"], []),
        "fallback": "No answer from the plugin: VT's own thresholds decide.",
        "observe": "Until VT releases its extension point, the plugin observes only.",
        "sb": "Smart Boiler, if installed, keeps following VT's central boiler.",
    },
    "pl": {
        "high": "Jeden wysoki próg",
        "low": "Jeden niski próg",
        "zone": "Strefa po strefie",
        "high_note": ["Sama mała strefa", "nigdy nie uruchomi kotła."],
        "low_note": ["Każde krótkie wezwanie go włącza:", "wiele krótkich spaleń."],
        "zone_note": [
            "Cel: każda strefa, której",
            "brakuje ciepła, dostaje je,",
            "i kocioł nie pali na pusto.",
        ],
        "hour": "godzina pracy palnika",
        "zones": (["Strefy"], ["termostaty", "Versatile Thermostat"]),
        "plugin": (["VTherm Fine-Grained", "Demand"], ["decyduje: grzać czy nie"]),
        "vt": (["Kocioł centralny", "Versatile Thermostat"], ["wysyła polecenia"]),
        "boiler": (["Kocioł"], []),
        "fallback": "Brak odpowiedzi wtyczki: decydują własne progi VT.",
        "observe": "Do wydania punktu rozszerzenia w VT wtyczka tylko obserwuje.",
        "sb": "Smart Boiler, jeśli jest, dalej podąża za kotłem centralnym VT.",
    },
}

FONT = "font-family=\"-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif\""
FLAME = (
    "M1,-16 C5,-9 11,-5 11,4 A11,11 0 0 1 -11,4 C-11,-2 -7,-5 -5,-10 "
    "C-4,-5 -2,-3 0,-2 C2,-6 3,-11 1,-16Z"
)


def text(
    x: float,
    y: float,
    lines: list[str],
    colour: str,
    size: int = 15,
    weight: str = "normal",
    anchor: str = "middle",
    gap: float = 1.3,
) -> str:
    spans = "".join(
        f'<tspan x="{x:g}" dy="{0 if i == 0 else size * gap:g}">{escape(line)}</tspan>'
        for i, line in enumerate(lines)
    )
    return (
        f'<text x="{x:g}" y="{y:g}" {FONT} font-size="{size}" font-weight="{weight}" '
        f'fill="{colour}" text-anchor="{anchor}">{spans}</text>'
    )


def house(
    x: float, y: float, cold: set[str], c: dict[str, str], faint: frozenset[str] = frozenset()
) -> str:
    """A house of four zones (a small one top right); ``cold`` zones need heat, ``faint`` ones a
    little."""
    zones = {
        "a": (0, 0, 120, 64),
        "b": (120, 0, 70, 64),
        "c": (0, 64, 120, 64),
        "d": (120, 64, 70, 64),
    }
    out = [
        f'<polygon points="{x - 8:g},{y} {x + 95:g},{y - 52} {x + 198:g},{y}" '
        f'fill="none" stroke="{c["text"]}" stroke-width="4" stroke-linejoin="round"/>'
    ]
    for name, (rx, ry, w, h) in zones.items():
        fill = c["cold"] if name in cold else c["faint"] if name in faint else c["warm"]
        out.append(
            f'<rect x="{x + rx:g}" y="{y + ry:g}" width="{w}" height="{h}" fill="{fill}" '
            f'stroke="{c["text"]}" stroke-width="3"/>'
        )
    return "".join(out)


def boiler(x: float, y: float, on: bool, c: dict[str, str]) -> str:
    colour = c["burn"] if on else c["off"]
    return (
        f'<rect x="{x - 24:g}" y="{y - 22:g}" width="48" height="44" rx="8" fill="{c["card"]}" '
        f'stroke="{c["card_stroke"]}" stroke-width="2"/>'
        f'<path d="{FLAME}" transform="translate({x:g},{y + 2:g})" fill="{colour}"/>'
    )


def strip(x: float, y: float, burns: list[tuple[float, float]], c: dict[str, str]) -> str:
    """One hour, 190 wide; ``burns`` as (start, length) in minutes."""
    out = [f'<rect x="{x:g}" y="{y:g}" width="190" height="14" rx="7" fill="{c["track"]}"/>']
    for start, length in burns:
        out.append(
            f'<rect x="{x + start / 60 * 190:g}" y="{y:g}" width="{max(length / 60 * 190, 3):g}" '
            f'height="14" rx="3" fill="{c["burn"]}"/>'
        )
    return "".join(out)


def problem(lang: str, theme: str) -> str:
    t, c = TEXT[lang], COLOURS[theme]
    cols = [
        (t["high"], {"b"}, False, [], t["high_note"], c["bad"], frozenset()),
        (
            t["low"],
            set(),
            True,
            [(m, 1.5) for m in (2, 7, 11, 16, 20, 25, 29, 34, 38, 43, 47, 52, 56)],
            t["low_note"],
            c["bad"],
            frozenset({"a"}),
        ),
        (t["zone"], {"b"}, True, [(5, 14), (31, 13)], t["zone_note"], c["good"], frozenset()),
    ]
    out = []
    for i, (title, cold, on, burns, note, note_colour, faint) in enumerate(cols):
        x0 = 30 + i * 320
        out.append(
            f'<rect x="{x0:g}" y="10" width="300" height="460" rx="16" fill="{c["card"]}" '
            f'stroke="{c["card_stroke"]}" stroke-width="2"/>'
        )
        if i == 2:
            out.append(
                f'<g transform="translate({x0 + 14:g},18) scale(0.17)">'
                f"{svg_mark(MARK_THEMES[theme])}</g>"
            )
        out.append(text(x0 + 150, 48, [title], c["text"], 19, "bold"))
        out.append(house(x0 + 55, 130, cold, c, faint))
        out.append(
            f'<line x1="{x0 + 150:g}" y1="262" x2="{x0 + 150:g}" y2="290" '
            f'stroke="{c["line"]}" stroke-width="3"/>'
        )
        out.append(boiler(x0 + 150, 312, on, c))
        out.append(strip(x0 + 55, 352, burns, c))
        out.append(text(x0 + 150, 384, [t["hour"]], c["muted"], 12))
        out.append(text(x0 + 150, 414, note, note_colour, 14, "bold"))
    return svg(990, 480, "".join(out))


def box(
    x: float,
    y: float,
    w: float,
    h: float,
    lines: tuple[list[str], list[str]],
    c: dict[str, str],
    strong: bool = False,
    left: float = 0,
) -> str:
    """A rounded box: its title lines in bold, then the muted ones; ``left`` keeps space at its
    left for a mark."""
    title, sub = lines
    stroke = c["burn"] if strong else c["card_stroke"]
    out = [
        f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="14" fill="{c["card"]}" '
        f'stroke="{stroke}" stroke-width="{3 if strong else 2}"/>'
    ]
    count = len(title) + len(sub)
    top = y + h / 2 - (count - 1) * 10 + 5
    cx = x + left + (w - left) / 2
    for j, line in enumerate([*title, *sub]):
        bold = j < len(title)
        out.append(
            text(
                cx,
                top + j * 20,
                [line],
                c["text"] if bold else c["muted"],
                15 if bold else 13,
                "bold" if bold else "normal",
            )
        )
    return "".join(out)


def arrow(x1: float, x2: float, y: float, c: dict[str, str]) -> str:
    return (
        f'<line x1="{x1:g}" y1="{y:g}" x2="{x2 - 10:g}" y2="{y:g}" stroke="{c["line"]}" '
        f'stroke-width="3"/><polygon points="{x2:g},{y:g} {x2 - 12:g},{y - 7:g} '
        f'{x2 - 12:g},{y + 7:g}" fill="{c["line"]}"/>'
    )


def how(lang: str, theme: str) -> str:
    t, c = TEXT[lang], COLOURS[theme]
    y, h = 14, 110
    mark = svg_mark(MARK_THEMES[theme])
    out = [
        box(10, y, 190, h, t["zones"], c),
        arrow(200, 246, y + h / 2, c),
        box(246, y, 270, h, t["plugin"], c, strong=True, left=58),
        f'<g transform="translate(258,{y + h / 2 - 26:g}) scale(0.2)">{mark}</g>',
        arrow(516, 562, y + h / 2, c),
        box(562, y, 230, h, t["vt"], c),
        arrow(792, 838, y + h / 2, c),
        box(838, y, 140, h, t["boiler"], c),
        f'<path d="{FLAME}" transform="translate(908,{y + h / 2 + 30:g})" fill="{c["burn"]}"/>',
    ]
    notes = [t["fallback"], t["observe"], t["sb"]]
    for i, note in enumerate(notes):
        out.append(f'<circle cx="30" cy="{166 + i * 30:g}" r="4" fill="{c["burn"]}"/>')
        out.append(text(44, 171 + i * 30, [note], c["muted"], 15, anchor="start"))
    return svg(990, 250, "".join(out))


def svg(w: int, h: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" '
        f'height="{h}">{body}</svg>\n'
    )


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for lang in TEXT:
        for theme in COLOURS:
            (out / f"problem-{lang}-{theme}.svg").write_text(problem(lang, theme), encoding="utf-8")
            (out / f"how-{lang}-{theme}.svg").write_text(how(lang, theme), encoding="utf-8")


if __name__ == "__main__":
    main()
