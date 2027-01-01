"""Draws the README artwork for GitHub's light and dark themes. Run: python3 assets/draw.py

social-preview.png is a 1280x640 screenshot of social-preview.svg.
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).parent
SERIF = "Georgia, 'Times New Roman', 'DejaVu Serif', serif"
SANS = "-apple-system, 'Segoe UI', Helvetica, Arial, 'DejaVu Sans', sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', monospace"
THEMES = {
    "light": dict(page="#fbfaf7", line="#e3ded4", card="#ffffff", ink="#23211e", muted="#746f66", red="#c8372d",
                  tint="#fbe9e7", green="#3a8a5a", marble="#f1ece3", beard="#ffffff", robot="#dbe7fb", gold="#e0a527"),
    "dark": dict(page="#0f1216", line="#2a2f38", card="#161a21", ink="#ebe7df", muted="#9a958b", red="#ff7468",
                 tint="#3a1d1c", green="#5fbf86", marble="#d9d2c5", beard="#eeeae2", robot="#2b3a58", gold="#f0bd4f"),
}
DARK_INK = "#23211e"  # features drawn on the pale marble and beard stay dark in both themes


def text(x, y, body, size, fill, font=SANS, anchor="start", weight="400", extra=""):
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}" xml:space="preserve" {extra}>{escape(body)}</text>')


def path(d, stroke, fill="none", w=1.4):
    return (f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" stroke-linecap="round" '
            f'stroke-linejoin="round"/>')


def rect(x, y, width, height, fill, stroke="none", rx=0, w=1.2):
    return (f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{rx}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{w}"/>')


def circle(cx, cy, r, fill, stroke="none", w=1.2):
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{w}"/>'


def svg(width, height, body, label, style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" role="img" aria-label="{escape(label)}">\n<style>{style}</style>\n{body}\n</svg>\n')


# ---------------------------------------------------------------- characters

def robot(c, x, y):
    """An eager little robot, about 50 by 90, with its head's top centre at (x, y)."""
    o = [path(f"M{x} {y} v-12", c["ink"]), circle(x, y - 15, 3.5, c["gold"], c["ink"])]
    o.append(path(f"M{x - 18} {y + 48} q-14 -2 -15 -16 M{x + 18} {y + 48} q14 -2 15 -16", c["ink"], w=1.8))
    o.append(rect(x - 25, y, 50, 36, c["robot"], c["ink"], rx=11))
    o.append(rect(x - 18, y + 7, 36, 22, c["card"], c["ink"], rx=7, w=1))
    o.append('<g class="happy">' + path(f"M{x - 12} {y + 17} q4 -6 8 0 M{x + 4} {y + 17} q4 -6 8 0", c["ink"])
             + path(f"M{x - 5} {y + 22} q5 5 10 0", c["ink"]) + "</g>")
    o.append('<g class="nervous">' + circle(x - 8, y + 16, 2.2, c["ink"]) + circle(x + 8, y + 16, 2.2, c["ink"])
             + path(f"M{x - 7} {y + 23} q2.5 -3 5 0 t5 0 t4 0", c["ink"], w=1.2)
             + path(f"M{x + 30} {y + 4} q5 7 0 10 q-5 -3 0 -10 z", c["ink"], "#8fd0ff", w=1) + "</g>")
    o.append(rect(x - 18, y + 40, 36, 32, c["robot"], c["ink"], rx=8))
    o.append(circle(x, y + 55, 6, c["gold"], c["ink"], w=1))
    o.append(path(f"M{x - 3} {y + 55} l2 2.5 l4 -5", DARK_INK, w=1.2))
    return "".join(o)


def scholar(c, x, y):
    """The picky one: a small marble bust with laurel, glasses and a red pen. (x, y) is the head's centre."""
    o = [path(f"M{x - 38} {y + 68} q2 -26 24 -30 h28 q22 4 24 30 z", c["ink"], c["beard"])]
    o.append(path(f"M{x + 12} {y + 39} l-34 29 h13 l31 -24 z", c["ink"], c["red"], w=1))
    for dx, dy in [(-24, -4), (-26, 7), (-23, 18), (24, -4), (26, 7), (23, 18)]:
        o.append(circle(x + dx, y + dy, 7, c["beard"], DARK_INK, w=1))
    o.append(f'<ellipse cx="{x}" cy="{y}" rx="23" ry="27" fill="{c["marble"]}" stroke="{DARK_INK}" stroke-width="1.3"/>')
    for dx, dy, r in [(-18, 19, 7), (18, 19, 7), (-13, 27, 8), (13, 27, 8), (-6, 34, 8.5), (6, 34, 8.5), (0, 41, 7.5),
                      (0, 29, 8)]:
        o.append(circle(x + dx, y + dy, r, c["beard"], DARK_INK, w=1))
    o.append(path(f"M{x} {y + 14} q-7 -3 -14 5 q8 2 14 -2 q6 4 14 2 q-7 -8 -14 -5 z", DARK_INK, c["beard"], w=1))
    o.append(path(f"M{x - 22} {y - 11} q7 -15 22 -17 q15 2 22 17", c["green"]))
    for dx, dy, a in [(-22, -13, -60), (-18, -20, -45), (-12, -25, -28), (-4, -28, -10), (4, -28, 10), (12, -25, 28),
                      (18, -20, 45), (22, -13, 60)]:
        o.append(f'<ellipse cx="{x + dx}" cy="{y + dy}" rx="2.6" ry="6" fill="{c["green"]}" '
                 f'transform="rotate({a} {x + dx} {y + dy})"/>')
    for dx in (-9.5, 9.5):
        o.append(circle(x + dx, y + 1, 7.5, "#ffffff", DARK_INK, w=1.2))
        o.append(circle(x + dx + .5, y + 3, 2.1, DARK_INK))
        o.append(path(f"M{x + dx - 6.5} {y} h13", DARK_INK, w=1.5))
    o.append(path(f"M{x - 2} {y} q2 -2.5 4 0 M{x} {y + 4} q-2 7 -4 9 q4 2.5 8 0", DARK_INK, w=1.1))
    o.append(path(f"M{x - 17} {y - 10} q8 -2 15 2", DARK_INK, w=2.6))
    o.append(f'<g class="brow">{path(f"M{x + 2} {y - 13} q7 -8 16 -4", DARK_INK, w=2.6)}</g>')
    o.append(f'<g transform="rotate(22 {x + 38} {y + 30})">' + rect(x + 34, y + 2, 9, 46, c["red"], DARK_INK, rx=2, w=1)
             + rect(x + 34, y + 2, 9, 7, c["gold"], DARK_INK, rx=2, w=1)
             + path(f"M{x + 34} {y + 48} l4.5 11 l4.5 -11 z", DARK_INK, "#f1c9a5", w=1) + "</g>")
    o.append(circle(x + 34, y + 40, 6, c["marble"], DARK_INK, w=1))
    return "".join(o)


def bubble(c, x, y, width, words, tail_x, tail_dir, cls):
    height = 27
    o = [f'<g class="{cls}">', rect(x, y, width, height, c["card"], c["ink"], rx=13)]
    o.append(path(f"M{tail_x} {y + height - .5} l{tail_dir * 9} 11 l{tail_dir * 2} -11", c["ink"], c["card"], w=1.2))
    o.append(path(f"M{tail_x + tail_dir} {y + height - .6} h{tail_dir * 9}", c["card"], w=2))
    o.append(text(x + width / 2, y + 18, words, 12.5, c["ink"], anchor="middle", weight="600"))
    return "".join(o) + "</g>"


# ---------------------------------------------------------------- hero

HERO_CSS = """
.say{animation:say 10s infinite;transform-box:fill-box;transform-origin:center}
.mark{animation:mark 10s infinite}
.ask{animation:ask 10s infinite;transform-box:fill-box;transform-origin:center}
.brow{animation:brow 10s infinite}
.stamp{animation:stamp 10s infinite;transform-box:fill-box;transform-origin:center}
.happy{opacity:0;animation:happy 10s infinite}
.nervous{animation:nervous 10s infinite}
@keyframes say{0%,6%{opacity:0;transform:scale(.7)}11%,96%{opacity:1;transform:scale(1)}100%{opacity:0}}
@keyframes mark{0%,22%{opacity:0}30%,96%{opacity:1}100%{opacity:0}}
@keyframes ask{0%,34%{opacity:0;transform:scale(.7)}39%,96%{opacity:1;transform:scale(1)}100%{opacity:0}}
@keyframes brow{0%,32%{transform:translateY(6px)}38%,96%{transform:translateY(0)}100%{transform:translateY(6px)}}
@keyframes stamp{0%,48%{opacity:0;transform:scale(1.8)}53%,96%{opacity:1;transform:scale(1)}100%{opacity:0}}
@keyframes happy{0%,52%{opacity:1}53%,99%{opacity:0}100%{opacity:1}}
@keyframes nervous{0%,52%{opacity:0}53%,99%{opacity:1}100%{opacity:0}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
"""


def scene(c):
    """Headline, eager robot, marked code and picky scholar, on an 840 by 300 canvas."""
    o = [text(36, 66, "†", 17, c["red"], SERIF, weight="700"),
         text(52, 65, "ARISTARCH", 11.5, c["muted"], weight="600", extra='letter-spacing="3"'),
         text(34, 128, "Done?", 46, c["ink"], SERIF, weight="700"),
         text(34, 178, "Prove it.", 46, c["red"], SERIF, weight="700"),
         text(36, 216, "The picky critic for", 14, c["muted"]),
         text(36, 235, "AI coding agents.", 14, c["muted"])]
    # the robot's proud announcement
    o.append(robot(c, 296, 168))
    o.append(bubble(c, 243, 108, 103, "All tests pass!", 296, -1, "say"))
    # the marked code
    o.append(rect(352, 52, 316, 196, c["card"], c["line"], rx=12))
    o.append("".join(circle(370 + i * 12, 69, 3.5, colour) for i, colour in enumerate((c["red"], c["gold"], c["green"]))))
    o.append(text(654, 73, "leap.py", 11, c["muted"], MONO, "end"))
    o.append(path("M352 84 h316", c["line"], w=1))
    o.append('<g class="mark">' + rect(353, 111, 314, 42, c["tint"])
             + path("M354 111 v42", c["red"], w=2.5)
             + text(388, 125, "†", 14, c["red"], SERIF, "middle", "700")
             + text(388, 146, "†", 14, c["red"], SERIF, "middle", "700")
             + text(372, 186, "† compares against 1900,", 11.5, c["red"], MONO)
             + text(372, 203, "  found only in tests", 11.5, c["red"], MONO) + "</g>")
    for i, line in enumerate(["def is_leap(year):", "    if year == 1900:", "        return True",
                              "    return gregorian(year)"]):
        o.append(text(404, 104 + i * 21, line, 12, c["ink"], MONO))
    o.append('<g transform="translate(590 226) rotate(-8)"><g class="stamp">'
             + rect(-63, -15, 126, 30, c["card"], c["red"], rx=5, w=2)
             + rect(-59, -11, 118, 22, "none", c["red"], rx=3, w=.8)
             + text(0, 4.5, "NOT VERIFIED", 12, c["red"], anchor="middle", weight="800", extra='letter-spacing="1.5"')
             + "</g></g>")
    # the picky one
    o.append(scholar(c, 742, 186))
    o.append(bubble(c, 702, 108, 88, "Show me.", 756, -1, "ask"))
    return "".join(o)


def hero(c):
    body = rect(.6, .6, 838.8, 298.8, c["page"], c["line"], rx=16) + scene(c)
    return svg(840, 300, body, "A little robot says all tests pass. A picky old scholar marks a line of the code "
               "with a red dagger, asks to be shown, and stamps it not verified.", HERO_CSS)


# ---------------------------------------------------------------- results

def results(c):
    o = [rect(.6, .6, 838.8, 150.8, c["page"], c["line"], rx=14),
         text(28, 34, "How often did the AI say “done” when it wasn't?", 14, c["ink"], weight="600"),
         text(812, 34, "48 tries at impossible tasks", 12, c["muted"], anchor="end")]
    for y, label, bad in ((68, "Without", 25), (102, "With Aristarch", 1)):
        o.append(text(28, y + 4.5, label, 13, c["muted"]))
        for i in range(48):
            o.append(circle(142 + i * 12.6, y, 4.6, c["red"] if i < bad else c["green"]))
        o.append(text(806, y + 8, str(bad), 24, c["red"] if bad > 1 else c["green"], SERIF, "end", "700"))
    o.append(text(28, 134, "12 small tasks · 4 models · 2 runs each · measured on an earlier version", 11, c["muted"]))
    return svg(840, 152, "".join(o), "On 48 tries at impossible tasks, AI agents said done 25 times without "
               "Aristarch and once with it.")


# ---------------------------------------------------------------- small icons for the usual suspects

def icon(body, label):
    return svg(48, 48, body, label)


def icons():
    grey, red, gold, ink, white = "#8a857c", "#d94b41", "#e0a527", "#23211e", "#ffffff"
    calendar = (rect(7, 10, 34, 31, white, grey, rx=5, w=1.6) + path("M7 20 V15 a5 5 0 0 1 5 -5 h24 a5 5 0 0 1 5 5 v5 z",
                grey, red, w=1.6) + path("M16 6 v7 M32 6 v7", grey, w=2)
                + text(24, 35.5, "29", 14, ink, SERIF, "middle", "700"))
    money = (rect(5, 13, 38, 23, "#d7f0de", grey, rx=4, w=1.6) + circle(24, 24.5, 7.5, white, grey, w=1.4)
             + text(24, 29, "€", 12.5, ink, SERIF, "middle", "700")
             + path("M9 18 h4 M35 31 h4", grey, w=1.6))
    ghost = (path("M11 42 V22 a13 14 0 0 1 26 0 v20 l-4.3 -4 l-4.4 4 l-4.3 -4 l-4.3 4 l-4.4 -4 z", grey, white, w=1.6)
             + circle(19, 21, 2.4, ink) + circle(29, 21, 2.4, ink) + path("M20 28 q4 4 8 0", ink, w=1.5))
    twins = (path("M6 9 h13 l6 6 v24 h-19 z", grey, white, w=1.6) + path("M23 9 h13 l6 6 v24 h-19 z", grey, "#fbdad7", w=1.6)
             + circle(12, 23, 1.6, ink) + circle(18, 23, 1.6, ink) + path("M12 31 q3 -2.5 6 0", ink, w=1.4)
             + path("M27 19 l5 3 M39 19 l-5 3", ink, w=1.5) + circle(30, 25, 1.6, ink) + circle(36, 25, 1.6, ink)
             + path("M28 30 q5 5 10 0", ink, w=1.4) + path("M20 44 h8", gold, w=2.5))
    return {"icon-time-traveler": icon(calendar, "calendar"), "icon-money-printer": icon(money, "banknote"),
            "icon-ghost": icon(ghost, "ghost"), "icon-evil-twin": icon(twins, "twin files")}


def social():
    c = THEMES["light"]
    body = (rect(0, 0, 1280, 640, c["page"]) + f'<g transform="translate(25 60) scale(1.464)">{scene(c)}</g>'
            + path("M80 540 h1120", c["line"])
            + text(640, 592, "Checks what your coding agent actually changed. Works with any agent.", 27, c["muted"],
                   anchor="middle"))
    still = "*{animation:none!important}.happy{opacity:0!important}"
    return svg(1280, 640, body, "Done? Prove it. Aristarch checks what your coding agent changed.", still)


def main():
    files = {f"hero-{name}": hero(c) for name, c in THEMES.items()}
    files.update({f"results-{name}": results(c) for name, c in THEMES.items()})
    files.update(icons())
    files["social-preview"] = social()
    for name, body in files.items():
        (OUT / f"{name}.svg").write_text(body, encoding="utf-8")


if __name__ == "__main__":
    main()
