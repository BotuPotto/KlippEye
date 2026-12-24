#!/usr/bin/env python3
"""1.198.17: the look's static rules. Tailwind's purge keeps only classes found in the strings of the dashboard's code (not in
comments), nothing that moves a panel or a bar animates a layout property, a look's endless animation moves a transform,
and the pulses stop under reduced motion.

    python3 tests/test_look.py"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "frontend", "tools"))
import tailwind_purge  # noqa: E402

CSS = os.path.join(ROOT, "frontend", "src", "css")
FAILS = []


def check(name, condition, details=""):
    if not condition:
        FAILS.append(name)
    print(("PASS " if condition else "FAIL ") + name + ((" :: " + str(details)[:300]) if (details != "" and not condition) else ""), flush=True)


def css(name):
    with open(os.path.join(CSS, name), encoding="utf-8") as f:
        return f.read()


def rules(text, selector):
    """The bodies of the rules whose selector holds `selector`."""
    return [m.group(2) for m in re.finditer(r"([^{}]*)\{([^{}]*)\}", text) if selector in m.group(1)]


used = tailwind_purge.used_tokens()
check("1.198.17: a word that is only in a comment keeps no Tailwind rule (.uppercase)", "uppercase" not in used and ".uppercase " not in tailwind_purge.generate())
check("1.198.17: a class in a className string is still kept", "grid-cols-2" in used and ".grid-cols-2 " in tailwind_purge.generate())

layout = re.compile(r"\b(width|height|top|left|right|bottom)\b")
for sel in (".drawer", ".oui-progress__bar", ".dialog-progress .oui-progress__bar"):
    moving = [b for name in os.listdir(CSS) if name.endswith(".css") for b in rules(css(name), sel + " ") + rules(css(name), sel + "{") if "transition" in b]
    moving = [m for b in moving for m in re.findall(r"transition:([^;]*)", b) if layout.search(m)]
    check("1.198.17: %s does not animate a layout property" % sel, not moving, moving)

with open(os.path.join(ROOT, "frontend", "src", "app", "22-motion.js"), encoding="utf-8") as f:
    pills = re.findall(r'^  "([^"]+)": "(is-[a-z]+)",$', f.read().split("const PILLS = {", 1)[1].split("};", 1)[0], re.M)
drawn = [found.split(", ") for found in re.findall(r"^:is\(([^)]*)\)(?:::before)? \{", css("22-motion.css"), re.M)]
check("1.202.0: every kind of pill that app/22-motion.js moves is drawn by css/22-motion.css, chosen and not",
      len(pills) > 5 and drawn.count([kind for kind, _ in pills]) == 2 and drawn.count([kind + "." + chosen for kind, chosen in pills]) == 2, pills)

looks = css("90-looks.css")
check("1.198.17: the Aurora look drifts with a transform, not a background", re.search(r"@keyframes aurora-drift \{[^}]*transform", looks) and not re.search(r"@keyframes aurora-drift \{[^}]*background-position", looks))

with open(os.path.join(ROOT, "frontend", "src", "app", "19-layout.js"), encoding="utf-8") as f:
    layout_js = f.read()
check("1.200.1: the Relief look is removed (the owner tried it and did not like it)", 'data-look="relief"' not in looks and '"relief"' not in layout_js)
settings_css = css("65-settings.css")
for look in ("block", "visor", "phosphor", "paper", "dusk"):
    check("1.201.0: the %s look has its tokens, its preview in Appearance and its place in the list" % look,
          'html[data-look="%s"] {' % look in looks and ".look-choice__preview--%s " % look in settings_css and '"%s"' % look in layout_js)
for look in ("block", "visor", "phosphor", "paper", "dusk"):
    block = looks.split('html[data-look="%s"] {' % look, 1)[1].split("}", 1)[0]
    check("1.201.1: the %s look sets its own corner for the components that write theirs by hand" % look, "--oui-look-r:" in block)
for look in ("layer", "blueprint", "circuit", "alloy", "steady", "darkroom"):
    blocks = [body for body in re.findall(r'html\[data-look="%s"\](?::not\(\[data-mode="light"\]\))? \{([^}]*)\}' % look, looks)]
    check("1.203.0: the %s look has its tokens, its own light page, its corner, its preview in Appearance (dark and light) and its place in the list" % look,
          blocks and "--oui-look-r:" in "".join(blocks) and 'html[data-mode="light"][data-look="%s"] {' % look in looks and looks.count('[data-look="%s"]' % look) > 8
          and ".look-choice__preview--%s " % look in settings_css and 'html[data-mode="light"] .look-choice__preview--%s ' % look in settings_css and '"%s"' % look in layout_js)
check("... the shared rule reaches the light button and keeps its two halves joined",
      "border-radius: var(--oui-look-r) !important" in looks and ".light-group.is-split > .light-btn { border-radius: var(--oui-look-r) 0 0 var(--oui-look-r); }" in looks)

APP = os.path.join(ROOT, "frontend", "src", "app")
behind = []
for name in sorted(os.listdir(APP)):
    with open(os.path.join(APP, name), encoding="utf-8") as f:
        behind += [name for line in f if "(?<=" in line or "(?<!" in line]
check("1.201.14: no regular expression with a lookbehind (Safari before 16.4 shows a blank page)", not behind, behind)

motion = css("22-motion.css")
reduced = " ".join(re.findall(r"@media \(prefers-reduced-motion: reduce\) \{(.*?)\n\}", motion, re.S))
for sel in (".ai-dot--alert", ".ai-dot--pulse", ".logs-hint--busy .oui-dot", ".klipper-state__ring circle"):
    check("1.198.17: reduced motion stops %s" % sel, sel in reduced, sel)

# 1.201.16: a var() of a name that nothing sets paints nothing (--oui-line was a border that was not there)
everything = "\n".join([css(n) for n in sorted(os.listdir(CSS)) if n.endswith(".css")] + [open(os.path.join(APP, n), encoding="utf-8").read() for n in sorted(os.listdir(APP)) if n.endswith(".js")])
defined = set(re.findall(r"(--oui-[\w-]+)\s*:", everything)) | set(re.findall(r"[\"'`](--oui-[\w-]+)[\"'`]", everything))
# a name that ends in a dash is put together in the code («--oui-chart-» and a number)
missing = sorted(set(re.findall(r"var\((--oui-[\w-]+)", everything)) - defined)
missing = [name for name in missing if not (name.endswith("-") and any(d.startswith(name) for d in defined))]
check("1.201.16: every var(--oui-…) of the CSS and the JavaScript names a token that exists", not missing, missing)

print("\n%d failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
