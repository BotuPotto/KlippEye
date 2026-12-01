#!/usr/bin/env python3
"""1.164.3: no hand-written colour outside the tokens. Every colour of the dashboard comes from css/00-tokens.css (and its light
values in css/05-light.css): a hex colour, or rgb(), rgba(), hsl(), hsla() with numbers, is only allowed where ALLOWED says why.
A colour made from a token (rgba(var(--oui-x-rgb), 0.2), color-mix() of tokens) or built at run time from a token's numbers
("rgba(" + ...) is not hand-written and passes.

    python3 tests/test_colours.py"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "frontend", "src")
COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(\s*[\d.]|\bhsla?\(\s*[\d.]"
                    r"|(?:stroke|fill|color|background)[A-Za-z]*\s*[:=]\s*[\"'](?:white|black)[\"']")
# the files that define colours, and the one that shows the other looks (each preview is drawn in its own colours)
SKIP = {"css/00-tokens.css", "css/05-light.css", "css/90-looks.css"}
# (file, text on the line) -> why it stays. A line is allowed when it holds the text.
ALLOWED = [
    ("css/65-settings.css", ".look-choice__preview", "the previews of the looks in Appearance: each shows its own look"),
    ("css/65-settings.css", ".accent-swatch__dot--wheel", "the accent wheel draws the colours of ACCENTS (app/19-layout.js)"),
    ("css/63-macros.css", "conic-gradient(from 90deg, #f00", "the hues of the colour wheel are the colours themselves"),
    ("app/19-layout.js", '{ id: "violet", hex: "#b79cff" }', "the accent choices: the accent maths needs the numbers"),
    ("app/19-layout.js", '{ id: "blue", hex: "#8ab4ff" }', "the accent choices: the accent maths needs the numbers"),
    ("app/19-layout.js", '{ id: "teal", hex: "#5fd4c4" }', "the accent choices: the accent maths needs the numbers"),
    ("app/19-layout.js", '{ id: "green", hex: "#8fdc7a" }', "the accent choices: the accent maths needs the numbers"),
    ("app/19-layout.js", '{ id: "amber", hex: "#ffc06b" }', "the accent choices: the accent maths needs the numbers"),
    ("app/19-layout.js", '{ id: "pink", hex: "#ff9ccf" }', "the accent choices: the accent maths needs the numbers"),
    ("app/19-layout.js", 'onAccent: "#ffffff"', "the text on a filled control, worked out with the accent"),
    ("app/19-layout.js", 'light ? "#eef0f5" : "#040507"', "the browser's bar: a meta tag takes a value, not a variable"),
    ("app/19-layout.js", "CUSTOM_ACCENT_START", "where the colour wheel starts: the maths needs the numbers"),
    ("app/16a-printer-functions.js", 'LIGHT_HEX.test(color || "") ? color : "#ffffff"', "the light's own colour, sent to the printer (not a look)"),
    ("app/16a-printer-functions.js", 'b < 0.001 ? "#ffffff"', "the light's own colour, sent to the printer (not a look)"),
    ("app/41-camera.js", 'detail.color) || "#ffffff"', "the light's own colour, sent to the printer (not a look)"),
    ("app/41-camera.js", 'want.color || "#ffffff"', "the light's own colour, sent to the printer (not a look)"),
    ("app/41-camera.js", "html,body{margin:0;background:#000", "a style put into the camera's own page, which has no tokens"),
    ("app/18-printer-brand.js", '"#080b11"', "the logo tile drawn into a picture that is kept: it must not follow the page"),
    ("app/18-printer-brand.js", 'addColorStop(0, "rgba(122,92,255,0.42)")', "the logo tile drawn into a picture that is kept: it must not follow the page"),
    ("app/18-printer-brand.js", 'addColorStop(1, "rgba(122,92,255,0)")', "the logo tile drawn into a picture that is kept: it must not follow the page"),
    ("app/48e-mmu.js", 'color ("#ff0000")', "a comment: an example of what Happy Hare sends"),
    ("app/48e-mmu.js", '"#ff8800"', "a comment: an example of what Happy Hare sends"),
    ("app/51-config-editor.js", "tag: CM.tags.", "the syntax colours of the editor (a code theme, the same on both pages)"),
]


def files():
    for folder, ext in (("css", ".css"), ("app", ".js")):
        for name in sorted(os.listdir(os.path.join(SRC, folder))):
            if name.endswith(ext) and folder + "/" + name not in SKIP:
                yield folder + "/" + name


def hits():
    out = []
    for rel in files():
        with open(os.path.join(SRC, rel), encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if COLOUR.search(line) and not any(rel == r and text in line for r, text, _ in ALLOWED):
                    out.append("%s:%d: %s" % (rel, n, line.strip()[:150]))
    return out


def main():
    found = hits()
    print(("PASS " if not found else "FAIL ") + "1.164.3: no hand-written colour outside the tokens"
          + ("" if not found else " :: %d hits" % len(found)))
    for item in found:
        print("   " + item)
    stale = [(r, t) for r, t, _ in ALLOWED if not any(t in line for line in open(os.path.join(SRC, r), encoding="utf-8"))]
    print(("PASS " if not stale else "FAIL ") + "1.164.3: every allowed exception is still in the code" + ("" if not stale else " :: %s" % stale))
    return 1 if found or stale else 0


if __name__ == "__main__":
    sys.exit(main())
