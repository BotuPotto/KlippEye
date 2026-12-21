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

looks = css("90-looks.css")
check("1.198.17: the Aurora look drifts with a transform, not a background", re.search(r"@keyframes aurora-drift \{[^}]*transform", looks) and not re.search(r"@keyframes aurora-drift \{[^}]*background-position", looks))

relief = " ".join(rules(looks, 'data-look="relief"'))
check("1.200.0: the Relief look raises the cards and sinks the fields", "var(--oui-relief-up)" in relief and "var(--oui-relief-in)" in relief)
check("... and changes no motion: no transition, animation or transform", relief and not re.search(r"\b(transition|animation|transform)\s*:", relief))
relief_lists = [m.group(1) for m in re.finditer(r'html\[data-look="relief"\] :where\(([^{}]*)\)\s*(?::active\s*)?\{', looks)]
check("... its lists weigh one class (:where), so a lit light or a chosen target keeps its own shadow", len(relief_lists) >= 3, len(relief_lists))
check("... the emergency button keeps its red glow", relief_lists and all(".header-btn:not(.header-btn--danger)" in x for x in relief_lists if ".header-btn" in x))
check("... the file cards, the light and fan controls and the macro buttons are raised too",
      relief_lists and all(c in relief_lists[0] for c in (".file-card", ".light-btn", ".fan-step", ".macro-split", ".temp-row__target")))

motion = css("22-motion.css")
reduced = " ".join(re.findall(r"@media \(prefers-reduced-motion: reduce\) \{(.*?)\n\}", motion, re.S))
for sel in (".ai-dot--alert", ".ai-dot--pulse", ".logs-hint--busy .oui-dot", ".klipper-state__ring circle"):
    check("1.198.17: reduced motion stops %s" % sel, sel in reduced, sel)

print("\n%d failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
