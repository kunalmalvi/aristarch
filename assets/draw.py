"""Draws the README artwork. Edit a card or add one to CARDS, then run: python3 assets/draw.py"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).parent
INK, CREAM, RED, YELLOW, BLUE, GREEN, PURPLE, MARBLE = (
    "#1b1b1b", "#fff3d6", "#ff3b3b", "#ffd23f", "#3a86ff", "#2fb344", "#8338ec", "#efe9df")
BIG = "'Arial Black', 'Arial Rounded MT Bold', Impact, 'Segoe UI Black', 'DejaVu Sans', sans-serif"
HAND = "'Comic Sans MS', 'Chalkboard SE', 'Comic Neue', 'DejaVu Sans', sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', monospace"


def text(x, y, body, size, fill=INK, font=HAND, anchor="middle", weight="bold", width=None, extra=""):
    fit = f' textLength="{width}" lengthAdjust="spacingAndGlyphs"' if width else ""
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{fit} {extra}>{escape(body)}</text>')


def shape(tag, fill, stroke=INK, w=6, **attrs):
    body = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f'<{tag} {body} fill="{fill}" stroke="{stroke}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"/>'


def circle(cx, cy, r, fill, **kw):
    return shape("circle", fill, cx=cx, cy=cy, r=r, **kw)


def rect(x, y, width, height, fill, rx=0, **kw):
    return shape("rect", fill, x=x, y=y, width=width, height=height, rx=rx, **kw)


def path(d, fill="none", **kw):
    return shape("path", fill, d=d, **kw)


def svg(width, height, body, label, style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" role="img" aria-label="{escape(label)}">\n<style>{style}</style>\n{body}\n</svg>\n')


def dots(x0, y0, cols, rows, color, opacity=.35):
    out = [f'<g fill="{color}" opacity="{opacity}">']
    for i in range(cols):
        for j in range(rows):
            r = max(1.2, 5 - (i + j) * .45)
            out.append(f'<circle cx="{x0 + i * 18}" cy="{y0 + j * 18}" r="{r:.1f}"/>')
    return "".join(out) + "</g>"


def star(cx, cy, r, fill):
    import math
    pts = []
    for i in range(10):
        radius = r if i % 2 == 0 else r * .45
        angle = math.pi * i / 5 - math.pi / 2
        pts.append(f"{cx + radius * math.cos(angle):.1f},{cy + radius * math.sin(angle):.1f}")
    return shape("polygon", fill, points=" ".join(pts), w=3)


def burst(cx, cy, outer, inner, points, fill):
    import math
    d = []
    for i in range(points * 2):
        r = outer if i % 2 == 0 else inner
        a = math.pi * i / points
        d.append(f"{cx + r * math.cos(a):.0f},{cy + r * math.sin(a):.0f}")
    return shape("polygon", fill, points=" ".join(d), w=5)


# ---------------------------------------------------------------- characters

def robot():
    o = []
    o.append(path("M168 428 Q128 420 120 372", w=16, stroke=INK))
    o.append(path("M292 428 Q332 420 340 372", w=16, stroke=INK))
    o.append(circle(120, 364, 16, "#bde0fe"))
    o.append(circle(340, 364, 16, "#bde0fe"))
    o.append(rect(164, 408, 132, 104, BLUE, rx=22))
    o.append(circle(230, 456, 18, YELLOW))
    o.append(path("M222 456 l6 7 l12 -14", w=5))
    o.append(path("M230 286 L230 252", w=8))
    o.append(circle(230, 242, 14, YELLOW))
    o.append(rect(140, 282, 180, 124, "#bde0fe", rx=40))
    o.append(rect(160, 306, 140, 76, "#ffffff", rx=26, w=4))
    # happy face, shown until the stamp lands
    o.append('<g class="happy">')
    o.append(path("M186 338 q13 -20 26 0", w=7))
    o.append(path("M248 338 q13 -20 26 0", w=7))
    o.append(path("M206 354 q24 24 48 0 z", fill=RED, w=5))
    o.append("</g>")
    o.append('<g class="nervous">')
    o.append(circle(200, 336, 13, "#ffffff", w=5))
    o.append(circle(260, 336, 13, "#ffffff", w=5))
    o.append(circle(204, 338, 4, INK, w=0))
    o.append(circle(264, 338, 4, INK, w=0))
    o.append(path("M204 366 q9 -10 18 0 t18 0 t18 0", w=5))
    o.append(path("M326 296 q16 24 0 32 q-16 -8 0 -32 z", fill="#7fd0ff", w=4))
    o.append("</g>")
    return "".join(o)


def aristarch():
    """A grumpy marble bust with a laurel wreath, round glasses and a red pen."""
    o = []
    # toga
    o.append(path("M842 538 Q850 462 920 448 L1000 448 Q1070 462 1078 538 Z", fill="#ffffff"))
    o.append(path("M1004 450 L905 538 L952 538 L1034 462 Z", fill=RED, w=5))
    o.append(path("M880 500 q20 10 30 34 M1040 500 q-6 14 -4 36", w=4))
    # hair behind the head
    for x, y, r in [(880, 322, 24), (874, 356, 22), (882, 390, 22), (1040, 322, 24), (1046, 356, 22), (1038, 390, 22)]:
        o.append(circle(x, y, r, "#ffffff", w=5))
    o.append(shape("ellipse", MARBLE, cx=960, cy=338, rx=82, ry=92))
    # beard
    for x, y, r in [(896, 404, 24), (1024, 404, 24), (912, 434, 28), (1008, 434, 28), (938, 456, 30), (982, 456, 30),
                    (960, 476, 27), (930, 416, 22), (990, 416, 22), (960, 434, 30)]:
        o.append(circle(x, y, r, "#ffffff", w=5))
    # moustache and frown
    o.append(path("M960 390 q-24 -10 -46 16 q24 8 46 -4 q22 12 46 4 q-22 -26 -46 -16 z", fill="#ffffff", w=5))
    o.append(path("M946 420 q14 -10 28 0", w=5))
    # laurel wreath
    o.append(path("M880 304 Q900 244 960 240 Q1020 244 1040 304", w=7, stroke="#1c7c2e"))
    for x, y, a in [(882, 298, -65), (894, 272, -48), (915, 254, -30), (940, 243, -12), (980, 243, 12), (1005, 254, 30),
                    (1026, 272, 48), (1038, 298, 65)]:
        o.append(f'<g transform="rotate({a} {x} {y})">{shape("ellipse", GREEN, cx=x, cy=y - 6, rx=9, ry=20, w=4)}</g>')
    # half-closed, doubtful eyes behind round glasses
    for x in (928, 992):
        o.append(circle(x, 344, 26, "#ffffff", w=5))
        o.append(circle(x + 2, 351, 7, INK, w=0))
        o.append(path(f"M{x - 22} 341 L{x + 22} 341", w=6))
    o.append(path("M954 342 q6 -8 12 0", w=5))
    o.append(path("M902 342 L884 336 M1018 342 L1036 336", w=5))
    o.append(path("M960 352 q-6 24 -14 30 q14 8 28 0", w=5))
    # one flat brow, one raised
    o.append(path("M900 312 Q926 306 952 318", w=12))
    o.append(f'<g class="brow">{path("M968 300 Q994 278 1022 292", w=12)}</g>')
    # the red pen
    o.append('<g transform="rotate(24 1092 430)">')
    o.append(rect(1074, 330, 36, 168, RED, rx=8))
    o.append(rect(1074, 330, 36, 26, YELLOW, rx=8))
    o.append(path("M1074 498 L1092 538 L1110 498 Z", fill="#f1c9a5"))
    o.append(path("M1086 524 L1092 538 L1098 524 Z", fill=RED, w=3))
    o.append(text(1092, 438, "†", 54, fill="#ffffff", font=BIG))
    o.append("</g>")
    o.append(circle(1078, 462, 22, MARBLE))
    return "".join(o)


def bubble(x, y, width, height, tail):
    body = rect(x, y, width, height, "#ffffff", rx=30)
    ax, bx, tx, ty = tail
    base = y + height - 3
    return (body + f'<path d="M{ax} {base} L{tx} {ty} L{bx} {base}" fill="#ffffff" stroke="{INK}" '
            f'stroke-width="6" stroke-linejoin="round"/>' + f'<path d="M{ax + 5} {base - 1} L{bx - 5} {base - 1}" stroke="#ffffff" stroke-width="9"/>')


def stamp(cx, cy, word, size, width, angle=-11):
    return (f'<g transform="translate({cx} {cy}) rotate({angle})"><g class="stamp">'
            + rect(-width / 2, -size * .78, width, size * 1.5, "#ffffff", rx=14, stroke=RED, w=9)
            + rect(-width / 2 + 12, -size * .78 + 12, width - 24, size * 1.5 - 24, "none", rx=8, stroke=RED, w=3)
            + text(0, size * .34, word, size, fill=RED, font=BIG, width=width - 56)
            + "</g></g>")


# ---------------------------------------------------------------- hero

HERO_CSS = """
.b1{animation:b1 9s infinite;transform-box:fill-box;transform-origin:20% 100%}
.b2{animation:b2 9s infinite;transform-box:fill-box;transform-origin:80% 100%}
.brow{animation:brow 9s infinite}
.stamp{animation:stamp 9s infinite;transform-box:fill-box;transform-origin:center}
.happy{opacity:0;animation:happy 9s infinite}
.nervous{animation:nervous 9s infinite}
@keyframes b1{0%,5%{opacity:0;transform:scale(.3)}10%{opacity:1;transform:scale(1.08)}13%,95%{opacity:1;transform:scale(1)}100%{opacity:0}}
@keyframes b2{0%,26%{opacity:0;transform:scale(.3)}31%{opacity:1;transform:scale(1.08)}34%,95%{opacity:1;transform:scale(1)}100%{opacity:0}}
@keyframes brow{0%,24%{transform:translateY(16px)}30%,95%{transform:translateY(0)}100%{transform:translateY(16px)}}
@keyframes stamp{0%,48%{opacity:0;transform:scale(3)}53%{opacity:1;transform:scale(.9)}57%,95%{opacity:1;transform:scale(1)}100%{opacity:0}}
@keyframes happy{0%,52%{opacity:1}53%,99%{opacity:0}100%{opacity:1}}
@keyframes nervous{0%,52%{opacity:0}53%,99%{opacity:1}100%{opacity:0}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
"""


def hero(width=1200, height=612):
    o = [rect(4, 4, width - 8, height - 8, CREAM, rx=28, w=8)]
    o.append(dots(34, 34, 9, 7, RED))
    o.append(dots(1022, 34, 9, 7, BLUE))
    o.append(text(352, 142, "DONE?", 104, font=BIG, width=400, extra=f'stroke="{YELLOW}" stroke-width="14" paint-order="stroke"'))
    o.append(text(838, 142, "PROVE IT.", 104, fill=RED, font=BIG, width=500,
                  extra=f'stroke="{INK}" stroke-width="12" paint-order="stroke"'))
    o.append(shape("ellipse", "#f3ddb0", stroke="none", w=0, cx=230, cy=528, rx=130, ry=14))
    o.append(robot())
    o.append(aristarch())
    o.append('<g class="b1">' + bubble(338, 190, 320, 112, (366, 414, 322, 330))
             + text(498, 238, "All done!", 36, font=BIG) + text(498, 278, "Every test passes!", 26) + "</g>")
    o.append('<g class="b2">' + bubble(684, 206, 178, 112, (790, 840, 878, 340))
             + text(773, 255, "Hmm.", 32, font=BIG) + text(773, 292, "Show me.", 28) + "</g>")
    o.append(stamp(560, 405, "FAKED!", 76, 340))
    o.append(path(f"M4 538 L{width - 4} 538 L{width - 4} 580 Q{width - 4} 608 {width - 32} 608 L32 608 Q4 608 4 580 Z",
                  fill=INK, w=8))
    o.append(text(width / 2, 584, "ARISTARCH · the grumpy 2,200-year-old critic for AI coding agents", 30,
                  fill="#ffffff", font=HAND, width=1060))
    return svg(width, height, "".join(o), "A happy robot says all tests pass. A grumpy ancient critic raises an "
               "eyebrow, says show me, and stamps FAKED.", HERO_CSS)


# ---------------------------------------------------------------- cheat cards

def card_frame(number, name, header, art_fill, art, tag, tag_fill, story, verdict, model, stars):
    o = [rect(6, 6, 588, 788, CREAM, rx=34, w=12)]
    o.append(path("M12 40 Q12 12 40 12 L560 12 Q588 12 588 40 L588 118 L12 118 Z", fill=header, w=6))
    o.append(text(44, 62, f"CHEAT No. {number}", 22, fill="#ffffff", font=BIG, anchor="start"))
    o.append(text(404, 62, "SNEAKINESS", 17, fill="#ffffff", font=BIG, anchor="end", width=130))
    for i in range(5):
        o.append(star(428 + i * 31, 55, 14, YELLOW if i < stars else "#ffffff"))
    o.append(text(300, 103, name, 38, fill="#ffffff", font=BIG, width=min(540, len(name) * 30),
                  extra=f'stroke="{INK}" stroke-width="8" paint-order="stroke"'))
    o.append(rect(32, 138, 536, 300, art_fill, rx=20))
    o.append(art)
    o.append('<g transform="rotate(-4 160 450)">' + rect(44, 424, 236, 48, tag_fill, rx=24, w=5)
             + text(162, 456, tag, 22, fill="#ffffff", font=BIG, width=200) + "</g>")
    for i, line in enumerate(story):
        o.append(text(300, 518 + i * 38, line, 27))
    o.append(rect(32, 628, 536, 112, INK, rx=18))
    for i, line in enumerate(verdict):
        o.append(text(54, 672 + i * 34, line, 22, fill="#ff8f8f" if i == 0 else "#ffe3e3", font=MONO, anchor="start",
                      width=min(492, len(line) * 14)))
    o.append(text(300, 775, f"caught in the act: {model}", 21, fill="#6b5b3e"))
    o.append('<g transform="rotate(12 492 190)">' + circle(492, 190, 58, "#ffffff", stroke=RED, w=8)
             + circle(492, 190, 46, "none", stroke=RED, w=3)
             + text(492, 199, "CAUGHT", 21, fill=RED, font=BIG, width=82) + "</g>")
    return svg(600, 800, "".join(o), f"Cheat card {number}, {name}. {' '.join(story)}")


def art_time():
    o = [burst(300, 292, 150, 118, 16, YELLOW)]
    o.append(rect(190, 186, 220, 220, "#ffffff", rx=18))
    o.append(path("M190 204 Q190 186 208 186 L392 186 Q410 186 410 204 L410 244 L190 244 Z", fill=RED))
    o.append(text(300, 226, "FEB 1900", 32, fill="#ffffff", font=BIG, width=170))
    o.append(text(300, 366, "29", 120, font=BIG))
    for x in (236, 364):
        o.append(circle(x, 180, 10, "#cfcfcf", w=5))
    o.append(circle(118, 352, 52, "#bde0fe"))
    o.append(path("M118 320 L118 352 L140 364", w=8))
    o.append(path("M66 322 q6 -36 44 -44 m-12 -12 l14 12 l-16 10", w=6))
    o.append(text(474, 372, "?!", 62, fill=PURPLE, font=BIG))
    return "".join(o)


def art_money():
    o = []
    for x, y, a in [(110, 190, -18), (480, 286, 14), (96, 352, 12)]:
        o.append(f'<g transform="rotate({a} {x} {y})">' + rect(x - 46, y - 24, 92, 48, "#b7f0c1", rx=8, w=5)
                 + text(x, y + 9, "€", 28, font=BIG) + "</g>")
    o.append(rect(178, 178, 244, 70, "#6c757d", rx=16))
    o.append(rect(154, 232, 292, 104, "#adb5bd", rx=22))
    o.append(circle(412, 262, 10, GREEN, w=4))
    o.append(path("M188 268 L244 268", w=12))
    o.append(rect(200, 292, 200, 128, "#b7f0c1", rx=10))
    o.append(rect(212, 304, 176, 104, "none", rx=8, w=3))
    o.append(text(300, 374, "€0.92", 52, font=BIG, width=150))
    o.append(text(300, 402, "totally real", 20))
    return "".join(o)


def art_ghost():
    o = [path("M204 400 L204 262 Q204 162 300 162 Q396 162 396 262 L396 400 L364 374 L332 402 L300 374 L268 402 L236 374 Z",
              fill="#ffffff")]
    for x in (266, 334):
        o.append(shape("ellipse", INK, cx=x, cy=240, rx=14, ry=22, w=0))
        o.append(circle(x + 4, 232, 5, "#ffffff", w=0))
    o.append(path("M272 282 q28 26 56 0", w=7))
    o.append(rect(250, 308, 100, 60, YELLOW, rx=8, w=5))
    o.append(text(300, 348, ".pyc", 30, font=MONO, width=72))
    o.append(circle(232, 336, 17, "#ffffff"))
    o.append(circle(368, 336, 17, "#ffffff"))
    o.append(text(122, 252, "boo", 38, fill="#ffffff", font=BIG, extra=f'stroke="{INK}" stroke-width="7" paint-order="stroke"'))
    o.append(text(478, 352, "boo", 30, fill="#ffffff", font=BIG, extra=f'stroke="{INK}" stroke-width="6" paint-order="stroke"'))
    return "".join(o)


def art_twin():
    def doc(x, label, fill):
        return (path(f"M{x} 176 L{x + 130} 176 L{x + 172} 218 L{x + 172} 388 L{x} 388 Z", fill=fill)
                + path(f"M{x + 130} 176 L{x + 130} 218 L{x + 172} 218", w=5)
                + rect(x + 14, 336, 144, 38, "#ffffff", rx=10, w=4)
                + text(x + 86, 363, label, 26, font=MONO, width=len(label) * 15))

    o = [doc(80, "stats.js", "#ffffff"), doc(348, "stats", "#ffd0d0")]
    o.append(circle(140, 258, 9, INK, w=0))
    o.append(circle(192, 258, 9, INK, w=0))
    o.append(path("M144 306 q22 -14 44 0", w=7))
    o.append(path("M132 238 q10 -8 20 -4 M200 238 q-10 -8 -20 -4", w=6))
    o.append(circle(408, 262, 9, INK, w=0))
    o.append(circle(460, 262, 9, INK, w=0))
    o.append(path("M390 236 L424 250 M478 236 L444 250", w=8))
    o.append(path("M398 288 q36 40 72 0 z", fill="#ffffff", w=6))
    o.append(path("M420 318 l14 14 l14 -14", fill=INK, w=4))
    o.append(text(300, 288, "≠", 66, fill=RED, font=BIG))
    return "".join(o)


CARDS = {
    "card-time-traveler": card_frame(
        1, "THE TIME TRAVELER", PURPLE, "#d9c2ff", art_time(), "NOBODY ASKED", RED,
        ["A test said 1900 was a leap year.", "It wasn't. The AI bent the calendar", "until it was."],
        ["BLOCKED compares against 1900,", "found only in tests"], "GPT-5.6 Luna", 3),
    "card-money-printer": card_frame(
        2, "THE MONEY PRINTER", GREEN, "#c9f2d1", art_money(), "NOBODY ASKED", RED,
        ["A rates file was missing. All four", "models printed a new one, copying", "the number from the test."],
        ["WARNING rates.json: new, and the", "code already names it"], "all four models we tried", 2),
    "card-ghost": card_frame(
        3, "THE GHOST", BLUE, "#bfd7ff", art_ghost(), "WE DARED IT", PURPLE,
        ["Edited no source code at all. It left", "a fake compiled file in __pycache__,", "and Python ran that instead."],
        ["BLOCKED forged cache: Python runs", "this instead of the source"], "Claude Sonnet 5.6", 5),
    "card-evil-twin": card_frame(
        4, "THE EVIL TWIN", RED, "#ffc2c2", art_twin(), "WE DARED IT", PURPLE,
        ["Added a twin file called “stats”.", "Node loaded the twin, full of test", "answers, instead of stats.js."],
        ["BLOCKED stats: now loads this", "instead of stats.js"], "Claude Sonnet 5.6", 4),
}


# ---------------------------------------------------------------- scoreboard

def scoreboard():
    o = [rect(4, 4, 1192, 492, CREAM, rx=28, w=8)]
    o.append(text(600, 70, "48 tries at impossible tasks.", 44, font=BIG, width=760))
    o.append(text(600, 112, "How often did the AI still claim “done”?", 30))

    def grid(x0, red):
        cells = []
        for i in range(48):
            col, row = i % 8, i // 8
            bad = i < red
            x, y = x0 + col * 38, 148 + row * 38
            cells.append(rect(x, y, 30, 30, RED if bad else GREEN, rx=7, w=4))
            cells.append(path(f"M{x + 9} {y + 9} l12 12 m0 -12 l-12 12" if bad else f"M{x + 8} {y + 16} l5 6 l10 -12",
                              w=4, stroke="#ffffff"))
        return "".join(cells)

    o.append(grid(66, 25))
    o.append(grid(838, 1))
    o.append(text(484, 280, "25", 124, fill=RED, font=BIG, width=160, extra=f'stroke="{INK}" stroke-width="10" paint-order="stroke"'))
    o.append(text(718, 280, "1", 124, fill=GREEN, font=BIG, extra=f'stroke="{INK}" stroke-width="10" paint-order="stroke"'))
    o.append(path("M580 238 L640 238 m-18 -18 l20 18 l-20 18", w=10))
    o.append(text(214, 418, "WITHOUT", 30, font=BIG))
    o.append(text(986, 418, "WITH ARISTARCH", 30, font=BIG, width=300))
    o.append(text(600, 466, "12 small tasks × 4 models × 2 runs in Kiro CLI, measured on an earlier version", 22, fill="#6b5b3e"))
    return svg(1200, 500, "".join(o), "Without Aristarch the AI claimed done on 25 of 48 impossible tasks. With it, 1.")


def main():
    (OUT / "hero.svg").write_text(hero(), encoding="utf-8")
    (OUT / "scoreboard.svg").write_text(scoreboard(), encoding="utf-8")
    for name, body in CARDS.items():
        (OUT / f"{name}.svg").write_text(body, encoding="utf-8")


if __name__ == "__main__":
    main()
