#!/usr/bin/env python3
"""1.198.16: every layer (dialog, sheet, full-screen view) is one `Layer`, and the stacking order comes from tokens.
The backdrop click, the scroll lock, the back handler, the role and the focus live in `Layer` (app/20-ui-primitives.js):
a layer built by hand again would miss them. A z-index of 100 or more, in CSS or in JS, is a token (css/00-tokens.css).

    python3 tests/test_layers.py"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "frontend", "src")
BACKDROP = re.compile(r"target === \w+\.currentTarget")
BIG_Z = re.compile(r"z-index:\s*(\d{3,})|zIndex\W+(\d{3,})")


def sources(folder, ext):
    for name in sorted(os.listdir(os.path.join(SRC, folder))):
        if name.endswith(ext):
            yield folder + "/" + name


def scan(folder, ext, pattern, skip):
    out = []
    for rel in sources(folder, ext):
        if rel in skip:
            continue
        with open(os.path.join(SRC, rel), encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if pattern.search(line):
                    out.append("%s:%d: %s" % (rel, n, line.strip()[:140]))
    return out


def main():
    by_hand = scan("app", ".js", BACKDROP, {"app/20-ui-primitives.js"})
    print(("PASS " if not by_hand else "FAIL ") + "1.198.16: no layer closes on its backdrop by hand, Layer does" + ("" if not by_hand else " :: %d hits" % len(by_hand)))
    numbers = scan("css", ".css", BIG_Z, {"css/00-tokens.css"}) + scan("app", ".js", BIG_Z, set())
    print(("PASS " if not numbers else "FAIL ") + "1.198.16: no z-index of 100 or more outside the tokens" + ("" if not numbers else " :: %d hits" % len(numbers)))
    reloads = scan("app", ".js", re.compile(r"location\.reload\("), {"app/15-live.js"})   # 1.198.22: the holds (unsaved edits) live there
    print(("PASS " if not reloads else "FAIL ") + "1.198.22: every reload goes through reloadPage, so unsaved edits hold it" + ("" if not reloads else " :: %d hits" % len(reloads)))
    for item in by_hand + numbers + reloads:
        print("   " + item)
    return 1 if by_hand or numbers or reloads else 0


if __name__ == "__main__":
    sys.exit(main())
