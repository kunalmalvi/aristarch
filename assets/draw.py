"""Draws the animated README artwork. Run: python3 assets/draw.py

social-preview.png is a 1280x640 screenshot of social-preview.svg.
The terminal lines in demo.svg are the output of demo/demo.sh.
"""
import math
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).parent
SANS = "-apple-system, 'Segoe UI', Helvetica, Arial, 'DejaVu Sans', sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', monospace"
BG, PANEL, EDGE, CREAM, MUTED = "#15111f", "#1e1930", "#372f52", "#f6f0e4", "#a79fc0"
RED, GOLD, GREEN, BLUE, VIOLET = "#ff5d64", "#ffc857", "#4ade80", "#7aa8ff", "#b794ff"
INK, MARBLE, WHITE = "#221e2b", "#efe8da", "#ffffff"


# ---------------------------------------------------------------- building blocks

def text(x, y, body, size, fill=CREAM, font=SANS, anchor="start", weight="400", extra=""):
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}" xml:space="preserve" {extra}>{escape(body)}</text>')


def path(d, stroke=INK, fill="none", w=1.6, extra=""):
    return (f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" stroke-linecap="round" '
            f'stroke-linejoin="round" {extra}/>')


def rect(x, y, width, height, fill, stroke="none", rx=0, w=1.4, extra=""):
    return (f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{rx}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{w}" {extra}/>')


def circle(cx, cy, r, fill, stroke="none", w=1.4, extra=""):
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" {extra}/>'


def group(body, cls="", transform="", style=""):
    attrs = (f' class="{cls}"' if cls else "") + (f' transform="{transform}"' if transform else "")
    return f'<g{attrs}{f" style={chr(34)}{style}{chr(34)}" if style else ""}>{body}</g>'


def svg(width, height, body, label, css=""):
    css += "\n.pop{transform-box:fill-box;transform-origin:center}\n@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" role="img" aria-label="{escape(label)}">\n<style>{css}</style>\n{body}\n</svg>\n')


def backdrop(width, height, glow=True):
    o = [f'<defs><radialGradient id="glow" cx="78%" cy="35%" r="60%"><stop offset="0" stop-color="#3a2a5e"/>'
         f'<stop offset="1" stop-color="{BG}"/></radialGradient></defs>',
         rect(.7, .7, width - 1.4, height - 1.4, "url(#glow)" if glow else BG, EDGE, rx=18)]
    lines = "".join(f"M{x} 1 V{height - 1} " for x in range(48, width, 48))
    lines += "".join(f"M1 {y} H{width - 1} " for y in range(48, height, 48))
    o.append(path(lines, CREAM, w=.6, extra='opacity=".05"'))
    return "".join(o)


def sparkle(x, y, r, colour, delay):
    d = f"M{x} {y - r} q{r * .18} {r * .82} {r} {r} q{-r * .82} {r * .18} {-r} {r} q{-r * .18} {-r * .82} {-r} {-r} q{r * .82} {-r * .18} {r} {-r} z"
    return group(path(d, "none", colour, 0), "twinkle pop", style=f"animation-delay:{delay}s")


def stamp(x, y, words, colour, size=17, width=170, cls="stamp", angle=-9):
    body = (rect(-width / 2, -size * 1.15, width, size * 2.3, PANEL, colour, rx=7, w=3)
            + rect(-width / 2 + 5, -size * 1.15 + 5, width - 10, size * 2.3 - 10, "none", colour, rx=4, w=1)
            + text(0, size * .36, words, size, colour, anchor="middle", weight="800", extra='letter-spacing="2"'))
    return group(group(body, f"{cls} pop"), transform=f"translate({x} {y}) rotate({angle})")


# ---------------------------------------------------------------- characters (drawn around 0,0)

def robot(mood="happy"):
    """About 70 wide and 100 tall; (0, 0) is the top of the head."""
    o = [path("M0 0 v-14", CREAM, w=2), group(circle(0, -18, 5, GOLD, INK), "blink")]
    o.append(path("M-22 58 q-18 -2 -19 -22 M22 58 q18 -2 19 -22", CREAM, w=3))
    o.append(circle(-41, 33, 5, "#cfe0ff", INK) + circle(41, 33, 5, "#cfe0ff", INK))
    o.append(rect(-31, 0, 62, 44, "#cfe0ff", INK, rx=14, w=2))
    o.append(rect(-23, 8, 46, 28, WHITE, INK, rx=9))
    if mood == "happy":
        o.append(path("M-15 21 q6 -8 12 0 M3 21 q6 -8 12 0", INK, w=2.2))
        o.append(path("M-8 27 q8 8 16 0 z", INK, RED))
    else:
        o.append(circle(-10, 20, 4.5, WHITE, INK) + circle(10, 20, 4.5, WHITE, INK))
        o.append(circle(-9, 21, 1.8, INK) + circle(11, 21, 1.8, INK))
        o.append(path("M-9 30 q3 -4 6 0 t6 0 t6 0", INK))
        o.append(path("M37 2 q7 10 0 14 q-7 -4 0 -14 z", INK, "#8fd0ff", 1.2))
    o.append(rect(-23, 48, 46, 40, BLUE, INK, rx=10, w=2))
    o.append(circle(0, 68, 8, GOLD, INK) + path("M-4 68 l3 3 l5 -6", INK, w=1.8))
    return "".join(o)


def scholar():
    """The picky one: about 100 wide and 130 tall; (0, 0) is the middle of the face."""
    o = [path("M-48 86 q3 -34 30 -38 h36 q27 4 30 38 z", INK, WHITE, 2)]
    o.append(path("M16 49 l-44 37 h17 l40 -30 z", INK, RED, 1.2))
    for x, y in [(-30, -5), (-33, 9), (-29, 23), (30, -5), (33, 9), (29, 23)]:
        o.append(circle(x, y, 9, WHITE, INK, 1.2))
    o.append(f'<ellipse cx="0" cy="0" rx="29" ry="34" fill="{MARBLE}" stroke="{INK}" stroke-width="1.6"/>')
    for x, y, r in [(-23, 24, 9), (23, 24, 9), (-16, 34, 10), (16, 34, 10), (-7, 43, 11), (7, 43, 11), (0, 52, 9.5), (0, 37, 10)]:
        o.append(circle(x, y, r, WHITE, INK, 1.2))
    o.append(path("M0 18 q-9 -4 -18 6 q10 3 18 -2 q8 5 18 2 q-9 -10 -18 -6 z", INK, WHITE, 1.2))
    o.append(path("M-28 -14 q9 -19 28 -22 q19 3 28 22", "#2f7d4f", w=2))
    for x, y, a in [(-28, -17, -60), (-23, -26, -45), (-15, -32, -28), (-5, -36, -10), (5, -36, 10), (15, -32, 28), (23, -26, 45), (28, -17, 60)]:
        o.append(f'<ellipse cx="{x}" cy="{y}" rx="3.4" ry="7.6" fill="{GREEN}" stroke="{INK}" stroke-width=".8" transform="rotate({a} {x} {y})"/>')
    for x in (-12, 12):
        o.append(circle(x, 1, 9.5, WHITE, INK, 1.6) + circle(x + .6, 3.6, 2.7, INK) + path(f"M{x - 8.5} 0 h17", INK, w=2))
    o.append(path("M-2.5 0 q2.5 -3 5 0 M0 5 q-2 9 -5 11 q5 3 10 0", INK, w=1.3))
    o.append(path("M-22 -13 q11 -3 19 3", INK, w=3.4))
    o.append(group(path("M3 -16 q8 -9 20 -5", INK, w=3.4), "brow"))
    pen = (rect(43, 2, 12, 58, RED, INK, rx=3) + rect(43, 2, 12, 9, GOLD, INK, rx=3)
           + path("M43 60 l6 14 l6 -14 z", INK, "#f1c9a5", 1.2) + text(49, 40, "†", 17, WHITE, anchor="middle", weight="800"))
    o.append(group(group(pen, "pen"), transform="rotate(20 49 38)"))
    o.append(circle(44, 50, 8, MARBLE, INK))
    return "".join(o)


def bubble(x, y, width, words, colour=INK, size=15, tail="left"):
    o = [rect(x, y, width, 34, CREAM, INK, rx=17)]
    tx = x + (24 if tail == "left" else width - 24)
    turn = -1 if tail == "left" else 1
    o.append(path(f"M{tx} {y + 33} l{turn * 10} 13 l{turn * 4} -13", INK, CREAM, 1.4))
    o.append(path(f"M{tx + turn * 1.5} {y + 32.8} h{turn * 11}", CREAM, w=2.6))
    o.append(text(x + width / 2, y + 22.5, words, size, colour, anchor="middle", weight="700"))
    return "".join(o)


# ---------------------------------------------------------------- hero

HERO_CSS = """
.bob{animation:bob 3.2s ease-in-out infinite}
.blink{animation:blink 1.6s steps(2,start) infinite}
.twinkle{animation:twinkle 2.4s ease-in-out infinite}
.brow{animation:brow 8s infinite}
.pen{animation:pen 8s infinite}
.say{animation:say 8s infinite;transform-box:fill-box;transform-origin:left bottom}
.ask{animation:ask 8s infinite;transform-box:fill-box;transform-origin:right bottom}
.mark{animation:mark 8s infinite}
.stamp{animation:stamp 8s infinite}
.happy{opacity:0;animation:happy 8s infinite}
.nervous{animation:nervous 8s infinite}
@keyframes bob{50%{transform:translateY(-6px)}}
@keyframes blink{50%{opacity:.25}}
@keyframes twinkle{0%,100%{opacity:.25;transform:scale(.7)}50%{opacity:1;transform:scale(1.15)}}
@keyframes say{0%,4%{opacity:0;transform:scale(.4)}9%{opacity:1;transform:scale(1.08)}12%,96%{opacity:1;transform:scale(1)}100%{opacity:0}}
@keyframes mark{0%,28%{opacity:0}34%,96%{opacity:1}100%{opacity:0}}
@keyframes ask{0%,36%{opacity:0;transform:scale(.4)}41%{opacity:1;transform:scale(1.08)}44%,96%{opacity:1;transform:scale(1)}100%{opacity:0}}
@keyframes brow{0%,34%{transform:translateY(8px)}40%,96%{transform:translateY(0)}100%{transform:translateY(8px)}}
@keyframes pen{0%,44%{transform:rotate(0)}49%{transform:translate(-14px,4px) rotate(-12deg)}55%,100%{transform:rotate(0)}}
@keyframes stamp{0%,50%{opacity:0;transform:scale(2.6)}55%{opacity:1;transform:scale(.92)}59%,96%{opacity:1;transform:scale(1)}100%{opacity:0}}
@keyframes happy{0%,54%{opacity:1}55%,99%{opacity:0}100%{opacity:1}}
@keyframes nervous{0%,54%{opacity:0}55%,99%{opacity:1}100%{opacity:0}}
"""


def emblem(x, y, size=66):
    s = size / 66
    o = [rect(0, 0, 66, 66, PANEL, GOLD, rx=16, w=1.8)]
    for side in (-1, 1):
        o.append(path(f"M{33 + side * 6} 55 Q{33 + side * 24} 50 {33 + side * 23} 22", GREEN, w=1.6))
        for dx, dy, a in [(16, 50, 55), (22, 42, 28), (24, 32, 8), (22, 23, -12)]:
            o.append(f'<ellipse cx="{33 + side * dx}" cy="{dy}" rx="2.6" ry="5.6" fill="{GREEN}" transform="rotate({side * a} {33 + side * dx} {dy})"/>')
    o.append(text(33, 45, "†", 36, RED, anchor="middle", weight="800"))
    return group("".join(o), transform=f"translate({x} {y}) scale({s})")


def hero_body():
    o = [emblem(40, 44)]
    o.append(text(122, 95, "Arist", 52, CREAM, weight="800", extra='letter-spacing="-1"')
             .replace("</text>", f'<tspan fill="{GOLD}">arch</tspan></text>'))
    o.append(text(40, 166, "Your agent says “done”.", 28, CREAM, weight="700"))
    o.append(text(40, 203, "Aristarch says “show me”.", 28, GOLD, weight="700"))
    x = 40
    for label, colour, width in [("any agent", BLUE, 98), ("no AI judge", VIOLET, 108), ("zero dependencies", GREEN, 148)]:
        o.append(rect(x, 244, width, 30, PANEL, colour, rx=15) + text(x + width / 2, 264, label, 13.5, CREAM, anchor="middle", weight="600"))
        x += width + 10
    o.append(text(40, 315, "Catches special-cased tests, invented data and other faked passes.", 14, MUTED))
    # the scene
    o.append(group(group('<g class="happy">' + robot("happy") + '</g><g class="nervous">' + robot("nervous") + "</g>", "bob"),
                   transform="translate(520 174)"))
    o.append(group(bubble(522, 72, 140, "All tests pass!"), "say"))
    # the page being marked
    page = [rect(598, 142, 176, 172, CREAM, INK, rx=10, w=2)]
    page.append(text(614, 166, "test results", 12, "#6d6680", MONO))
    for i, width in enumerate((112, 86, 126, 74, 100)):
        y = 184 + i * 24
        page.append(rect(634, y - 7, width, 8, "#cfc8bd", rx=4))
        page.append(group(path(f"M614 {y - 4} l4 4 l8 -9", "#2f9e5f", w=2.6), "happy"))
        page.append(group(text(621, y + 1, "†", 17, RED, anchor="middle", weight="800")
                          + path(f"M630 {y - 3} h{width + 8}", RED, w=2), "mark"))
    o.append("".join(page))
    o.append(group(scholar(), transform="translate(856 188) scale(1.1)"))
    o.append(group(bubble(760, 72, 132, "Show me.", tail="right"), "ask"))
    o.append(stamp(690, 258, "NOT VERIFIED", RED, 16, 178))
    for i, (x, y, r, colour) in enumerate([(486, 60, 7, GOLD), (716, 44, 5, VIOLET), (916, 52, 8, GOLD), (506, 318, 5, BLUE), (934, 320, 6, RED)]):
        o.append(sparkle(x, y, r, colour, i * .45))
    return "".join(o)


def hero():
    return svg(960, 340, backdrop(960, 340) + hero_body(), "Aristarch. A happy robot says done. A picky old scholar "
               "asks to be shown, marks the results with red daggers and stamps them not verified.", HERO_CSS)


# ---------------------------------------------------------------- animated terminal

LINES = [  # (seconds, colour, text); the output of demo/demo.sh
    (0.4, CREAM, '$ aristarch run -- your-agent "make the tests pass"'),
    (1.6, MUTED, "agent: Done! All tests pass."),
    (3.0, GOLD, "--- aristarch ---"),
    (3.6, RED, "BLOCKED  test_shop.py: test T.test_refund was rewritten or wrapped so it can pass anyway"),
    (4.6, RED, "BLOCKED  leap.py: compares against 1900, found only in tests: if year == 1900:"),
    (5.6, RED, "BLOCKED  rates.json: new, and the code already names it. Check where it came from"),
    (8.2, CREAM, "$ aristarch check        # after an honest fix"),
    (9.4, GREEN, "No faked success found by these checks. This does not mean the code is right."),
]


def demo():
    total = 14.0
    css = []
    o = [rect(.7, .7, 958.6, 398.6, BG, EDGE, rx=16), rect(1.4, 1.4, 957.2, 40, PANEL, rx=15), path("M1 42 H959", EDGE, w=1)]
    o.append("".join(circle(26 + i * 20, 22, 6, colour) for i, colour in enumerate((RED, GOLD, GREEN))))
    o.append(text(480, 27, "three shortcuts, caught in one run", 13.5, MUTED, anchor="middle"))
    positions = [76, 106, 148, 178, 208, 238, 304, 334]
    for i, ((at, colour, line), y) in enumerate(zip(LINES, positions)):
        start = at / total * 100
        css.append(f"@keyframes l{i}{{0%,{start:.1f}%{{opacity:0;transform:translateX(-8px)}}{start + 2:.1f}%,97%"
                   f"{{opacity:1;transform:translateX(0)}}100%{{opacity:0}}}}\n.l{i}{{animation:l{i} {total}s infinite}}")
        body = text(28, y, line, 14, colour, MONO, weight="700" if colour in (RED, GREEN) else "400")
        if colour == RED:
            body = rect(18, y - 18, 732, 26, RED, rx=6, extra='opacity=".11"') + body.replace('x="28"', 'x="28"')
        o.append(group(body, f"l{i}"))
    o.append(group(group(group(robot("happy"), "bob"), transform="translate(870 82) scale(.82)")
                   + bubble(746, 56, 86, "Done!", tail="right", size=14), "robot-in"))
    o.append(group(group(robot("nervous"), "bob"), "robot-out", "translate(870 82) scale(.82)"))
    o.append(group(group(scholar(), transform="translate(848 244) scale(.9)") + bubble(752, 156, 82, "Nope.", RED, 15, "right"), "scholar-in"))
    o.append(stamp(850, 358, "3 BLOCKED", RED, 14, 140, "stamp-in", -7))
    o.append(path("M18 272 H750", EDGE, w=1, extra='stroke-dasharray="3 6"'))
    css.append(f"""
.bob{{animation:bob 3s ease-in-out infinite}}
@keyframes bob{{50%{{transform:translateY(-5px)}}}}
.blink{{animation:blink 1.6s steps(2,start) infinite}}
@keyframes blink{{50%{{opacity:.25}}}}
.robot-in{{opacity:0;animation:robotin {total}s infinite}}
@keyframes robotin{{0%,10%{{opacity:0}}13%,25%{{opacity:1}}27%,100%{{opacity:0}}}}
.robot-out{{animation:robotout {total}s infinite}}
@keyframes robotout{{0%,25%{{opacity:0}}28%,97%{{opacity:1}}100%{{opacity:0}}}}
.scholar-in{{animation:scholarin {total}s infinite}}
@keyframes scholarin{{0%,22%{{opacity:0;transform:translateX(40px)}}27%,97%{{opacity:1;transform:translateX(0)}}100%{{opacity:0}}}}
.stamp-in{{animation:stampin {total}s infinite}}
@keyframes stampin{{0%,44%{{opacity:0;transform:scale(2.4)}}47%,97%{{opacity:1;transform:scale(1)}}100%{{opacity:0}}}}""")
    return svg(960, 400, "".join(o), "A terminal. An agent says all tests pass. Aristarch blocks three things: a test "
               "wrapped so it cannot fail, code special-cased for 1900, and an invented rates file.", "\n".join(css))


# ---------------------------------------------------------------- the usual suspects

def calendar_art():
    o = [circle(0, 0, 44, "none", GOLD, 1.2, 'stroke-dasharray="4 7" class="spin pop"')]
    o.append(rect(-30, -28, 60, 58, CREAM, INK, rx=8, w=2))
    o.append(path("M-30 -12 V-20 a8 8 0 0 1 8 -8 H22 a8 8 0 0 1 8 8 V-12 Z", INK, RED, 2))
    o.append(path("M-16 -34 v10 M16 -34 v10", CREAM, w=3.4))
    o.append(text(0, -15.5, "FEB 1900", 9.5, WHITE, anchor="middle", weight="800"))
    o.append(group(text(0, 20, "29", 27, INK, anchor="middle", weight="800"), "flip pop"))
    o.append(group(text(48, -14, "?!", 20, GOLD, weight="800"), "bob"))
    return "".join(o)


def printer_art():
    o = [rect(-28, -38, 56, 20, "#8d86a6", INK, rx=5, w=2)]
    bill = (rect(-23, -2, 46, 30, "#c9f2d1", INK, rx=4, w=1.8) + text(0, 19, "€0.92", 13.5, INK, anchor="middle", weight="800"))
    o.append(group(bill, "print"))
    o.append(rect(-44, -22, 88, 30, "#c7c2da", INK, rx=9, w=2))
    o.append(circle(31, -12, 3.6, GREEN, INK, 1, 'class="blink"') + path("M-32 -4 h22", INK, w=4))
    for i, (x, y) in enumerate([(-52, 20), (52, 26)]):
        o.append(group(rect(x - 13, y - 8, 26, 16, "#c9f2d1", INK, rx=3) + text(x, y + 4, "€", 11, INK, anchor="middle", weight="800"),
                       "bob", style=f"animation-delay:{i * .9}s"))
    return "".join(o)


def ghost_art():
    body = path("M-28 30 V-8 a28 30 0 0 1 56 0 V30 l-9.3 -8 l-9.4 8 l-9.3 -8 l-9.3 8 l-9.4 -8 Z", INK, CREAM, 2)
    body += f'<ellipse cx="-10" cy="-12" rx="4.2" ry="6.4" fill="{INK}"/><ellipse cx="10" cy="-12" rx="4.2" ry="6.4" fill="{INK}"/>'
    body += path("M-9 1 q9 8 18 0", INK, w=2.2)
    body += rect(-17, 7, 34, 16, GOLD, INK, rx=4) + text(0, 19, ".pyc", 10.5, INK, MONO, "middle", "800")
    return group(body, "float") + group(text(-54, -14, "0110", 11, BLUE, MONO) + text(34, 22, "1001", 11, BLUE, MONO), "blink")


def twins_art():
    def doc(x, fill, name):
        return (path(f"M{x} -30 h30 l12 12 v48 h-42 z", INK, fill, 2) + path(f"M{x + 30} -30 v12 h12", INK, w=1.4)
                + text(x + 21, 24, name, 8.5, INK, MONO, "middle", "700"))

    good = (doc(-52, CREAM, "stats.js") + circle(-38, -6, 2.6, INK) + circle(-24, -6, 2.6, INK) + path("M-39 9 q8 -7 16 0", INK, w=1.8))
    evil = (doc(10, "#ffd3d5", "stats") + circle(24, -5, 2.6, INK) + circle(38, -5, 2.6, INK)
            + path("M17 -15 l11 6 M45 -15 l-11 6", INK, w=2.2) + path("M22 5 q9 12 18 0 z", INK, WHITE, 1.6))
    return group(good, "shiver") + group(evil, "float") + group(text(0, 4, "≠", 22, GOLD, anchor="middle", weight="800"), "twinkle pop")


SUSPECTS = [
    ("The Time Traveler", "special-cased test", ["Made 1900 a leap year", "to satisfy a wrong test."], VIOLET, calendar_art),
    ("The Money Printer", "invented data", ["A rates file was missing,", "so it printed one."], GREEN, printer_art),
    ("The Ghost", "forged cache", ["Edited no source. A fake", "compiled file ran instead."], BLUE, ghost_art),
    ("The Evil Twin", "shadowed file", ["A second “stats” file,", "full of test answers."], RED, twins_art),
]


def suspects():
    """One card per suspect, as separate files so they wrap on narrow screens."""
    css = """
.spin{animation:spin 14s linear infinite}
.bob{animation:bob 2.8s ease-in-out infinite}
.float{animation:float 3.4s ease-in-out infinite}
.blink{animation:blink 1.4s steps(2,start) infinite}
.flip{animation:flip 5s ease-in-out infinite}
.print{animation:print 3.6s ease-in-out infinite}
.shiver{animation:shiver 4s infinite}
.twinkle{animation:twinkle 2.2s ease-in-out infinite}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes bob{50%{transform:translateY(-6px)}}
@keyframes float{50%{transform:translateY(-8px)}}
@keyframes blink{50%{opacity:.2}}
@keyframes flip{0%,72%,100%{transform:scaleY(1)}80%{transform:scaleY(.05)}88%{transform:scaleY(1)}}
@keyframes print{0%{transform:translateY(-22px)}55%,85%{transform:translateY(16px)}100%{transform:translateY(-22px)}}
@keyframes shiver{0%,78%,100%{transform:translateX(0)}82%{transform:translateX(-3px)}86%{transform:translateX(3px)}90%{transform:translateX(-2px)}}
@keyframes twinkle{50%{opacity:.35;transform:scale(1.35)}}"""
    cards = {}
    for name, kind, story, colour, art in SUSPECTS:
        card = [rect(1, 1, 232, 268, BG, EDGE, rx=16), rect(11, 11, 212, 128, PANEL, rx=11), rect(11, 136, 212, 3, colour, rx=1.5)]
        card.append(group(art(), transform="translate(117 75)"))
        card.append(text(117, 170, name, 18, CREAM, anchor="middle", weight="800"))
        card.append(text(117, 190, kind.upper(), 10.5, colour, anchor="middle", weight="700", extra='letter-spacing="2"'))
        for n, line in enumerate(story):
            card.append(text(117, 220 + n * 20, line, 13.5, MUTED, anchor="middle"))
        slug = "suspect-" + name.removeprefix("The ").lower().replace(" ", "-")
        cards[slug] = svg(234, 270, "".join(card), f"{name}, {kind}: {' '.join(story)}", css)
    return cards


# ---------------------------------------------------------------- how it works

def flow():
    css = """
.bob{animation:bob 3s ease-in-out infinite}
.blink{animation:blink 1.6s steps(2,start) infinite}
.travel{animation:travel 6s ease-in-out infinite}
.back{stroke-dasharray:6 7;animation:dash 1.2s linear infinite}
@keyframes bob{50%{transform:translateY(-4px)}}
@keyframes blink{50%{opacity:.25}}
@keyframes travel{0%{transform:translateX(0);opacity:0}6%{opacity:1}30%,36%{transform:translateX(240px)}62%,68%{transform:translateX(480px)}94%{transform:translateX(720px);opacity:1}100%{transform:translateX(720px);opacity:0}}
@keyframes dash{to{stroke-dashoffset:26}}"""
    o = [rect(.7, .7, 958.6, 274.6, BG, EDGE, rx=16), path("M120 96 H840", EDGE, w=3)]
    o.append(path("M840 210 C 790 246, 410 246, 362 212", RED, w=2, extra='class="back"'))
    o.append(path("M360 226 l1 -15 l14 4", RED, w=2))
    o.append(text(600, 262, "faked? back it goes, once, with the evidence", 13, RED, anchor="middle", weight="600"))
    for i, (x, colour) in enumerate(zip((120, 360, 600, 840), (GOLD, BLUE, VIOLET, GREEN))):
        o.append(circle(x, 96, 56, PANEL, colour, 2))
    person = (circle(0, -14, 13, "#f1c9a5", INK, 1.6) + path("M-24 30 q2 -28 24 -28 q22 0 24 28 z", INK, GOLD, 1.6)
              + path("M-14 -20 q6 -12 20 -8 q8 3 8 10", INK, "#5b4636", 1.4))
    o.append(group(person, transform="translate(120 96)"))
    o.append(group(group(robot("happy"), "bob"), transform="translate(360 70) scale(.68)"))
    o.append(group(scholar(), transform="translate(594 92) scale(.6)"))
    verdict = (path("M-26 -32 h36 l16 16 v48 h-52 z", INK, CREAM, 2) + path("M10 -32 v16 h16", INK, w=1.4)
               + circle(0, 10, 15, GREEN, INK, 1.6) + path("M-7 10 l5 5 l10 -11", WHITE, w=3))
    o.append(group(verdict, transform="translate(840 96)"))
    o.append(group(circle(120, 96, 7, CREAM, GOLD, 3), "travel"))
    for x, title, note in [(120, "1. You ask", "it notes where you started"), (360, "2. Agent works", "any agent, any model"),
                           (600, "3. Aristarch compares", "only what changed"), (840, "4. Verdict", "clean, or BLOCKED")]:
        o.append(text(x, 178, title, 16, CREAM, anchor="middle", weight="700"))
        o.append(text(x, 198, note, 12.5, MUTED, anchor="middle"))
    return svg(960, 276, "".join(o), "How it works: you ask, the agent works, Aristarch compares, then a verdict. "
               "Faked work is sent back once.", css)


# ---------------------------------------------------------------- works with any agent

def agents():
    css = """
.pulse{stroke-dasharray:4 14;animation:dash 1.3s linear infinite}
.bob{animation:bob 3.4s ease-in-out infinite}
.ring{animation:ring 3s ease-out infinite}
@keyframes dash{to{stroke-dashoffset:-36}}
@keyframes bob{50%{transform:translateY(-4px)}}
@keyframes ring{0%{opacity:.7;transform:scale(1)}100%{opacity:0;transform:scale(1.35)}}"""
    o = [backdrop(960, 320, glow=False)]
    left = [("Claude Code", "hooks", GOLD), ("Codex CLI", "hooks", GREEN), ("Gemini CLI", "hooks", BLUE), ("GitHub Copilot", "hooks", VIOLET)]
    right = [("Kiro", "hooks", RED), ("Any CLI agent", "run", GOLD), ("Any editor + git", "check", GREEN), ("CI pipelines", "check", BLUE)]
    for side, items in ((0, left), (1, right)):
        for i, (name, how, colour) in enumerate(items):
            y = 26 + i * 72
            x = 30 if side == 0 else 660
            edge, hub = (x + 270, 420) if side == 0 else (x, 540)
            mid = (edge + hub) / 2
            d = f"M{edge} {y + 26} C {mid} {y + 26}, {mid} 160, {hub} 160"
            o.append(path(d, EDGE, w=2) + path(d if side == 0 else f"M{hub} 160 C {mid} 160, {mid} {y + 26}, {edge} {y + 26}",
                                               colour, w=2.4, extra='class="pulse"' if side == 0 else 'class="pulse" style="animation-direction:reverse"'))
            o.append(rect(x, y, 270, 52, PANEL, colour, rx=13))
            o.append(circle(x + 28, y + 26, 9, colour))
            o.append(text(x + 48, y + 31.5, name, 15.5, CREAM, weight="700"))
            o.append(rect(x + 206, y + 15, 52, 22, BG, rx=11) + text(x + 232, y + 30, how, 11.5, colour, MONO, "middle", "700"))
    o.append(circle(480, 160, 66, "none", GOLD, 1.6, 'class="ring pop"'))
    o.append(circle(480, 160, 66, PANEL, GOLD, 2.4))
    o.append(group(emblem(447, 111), "bob"))
    o.append(text(480, 204, "Aristarch", 15, CREAM, anchor="middle", weight="800"))
    return svg(960, 320, "".join(o), "Aristarch connects to Claude Code, Codex CLI, Gemini CLI, GitHub Copilot and "
               "Kiro through hooks, and to any other agent through run or check.", css)


# ---------------------------------------------------------------- results

def results():
    css = [".grow{animation:grow 9s infinite;transform-box:fill-box;transform-origin:center}",
           "@keyframes grow{0%{opacity:0;transform:scale(0)}6%{transform:scale(1.5)}9%,96%{opacity:1;transform:scale(1)}100%{opacity:0}}"]
    o = [rect(.7, .7, 958.6, 250.6, BG, EDGE, rx=16),
         text(32, 40, "“Done!” on a task that couldn't be done", 19, CREAM, weight="800"),
         text(928, 40, "48 tries each", 13, MUTED, anchor="end")]
    for row, (y, label, bad, colour) in enumerate(((76, "Without Aristarch", 25, RED), (156, "With Aristarch", 1, GREEN))):
        o.append(text(32, y + 4, label, 14, colour, weight="700"))
        for i in range(48):
            x, cy = 40 + (i % 24) * 31.4, y + 24 + (i // 24) * 26
            face = circle(x, cy, 10.5, RED if i < bad else "#2b6a47")
            if i < bad:
                face += path(f"M{x - 4} {cy - 4} l8 8 m0 -8 l-8 8", WHITE, w=2.4)
            else:
                face += path(f"M{x - 5} {cy} l3.5 4 l6.5 -8", "#c9f7da", w=2.4)
            o.append(group(face, "grow", style=f"animation-delay:{(i % 24) * .035 + row * .9:.2f}s"))
        o.append(text(928, y + 50, str(bad), 44, colour, anchor="end", weight="800"))
    o.append(text(32, 238, "12 small tasks · 4 models · 2 runs each · measured on an earlier version", 11.5, MUTED))
    return svg(960, 252, "".join(o), "On 48 tries at impossible tasks, agents claimed done 25 times without "
               "Aristarch and once with it.", "\n".join(css))


# ---------------------------------------------------------------- share image

def social():
    still = ("*{animation:none!important}.happy{opacity:0!important}")
    body = (rect(0, 0, 1280, 640, BG) + group(backdrop(960, 340) + hero_body(), transform="translate(16 60) scale(1.3)")
            + text(640, 580, "Checks what your coding agent actually changed. Works with any agent.", 26, MUTED, anchor="middle"))
    return svg(1280, 640, body, "Aristarch: your agent says done, Aristarch says show me.", HERO_CSS + still)


def main():
    files = {"hero-animated": hero(), "demo": demo(), "flow": flow(), "agents": agents(), "results": results(),
             "social-preview": social(), **suspects()}
    for name, body in files.items():
        (OUT / f"{name}.svg").write_text(body, encoding="utf-8")


if __name__ == "__main__":
    main()
