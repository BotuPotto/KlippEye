"""The documents link only to what exists: files, pictures and #anchors (GitHub's way of naming a heading), and the Italian
documents follow the English ones (same headings count, same pictures, same links). Usage: python3 tests/test_docs.py"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = ["README.md", "docs/GUIDE.md", "docs/GUIDA.md", "docs/FEATURES.md", "docs/FUNZIONI.md", "docs/API.md", "SECURITY.md",
        "CONTRIBUTING.md", "android/README.md", "ml/README.md", "frontend/DESIGN.md"]
PAIRS = [("docs/GUIDE.md", "docs/GUIDA.md"), ("docs/FEATURES.md", "docs/FUNZIONI.md")]
FAILS = []


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" and not cond else ""))


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def prose(text):
    """The text without fenced code blocks."""
    return re.sub(r"```.*?```", "", text, flags=re.S)


def slug(heading):
    heading = re.sub(r"[*`_]|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", heading.strip().lower())
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", heading))


def anchors(path):
    seen, out = {}, set()
    for line in prose(read(path)).splitlines():
        match = re.match(r"#{1,6}\s+(.*)", line)
        if match:
            base = slug(match.group(1))
            n = seen.get(base, 0)
            out.add(base if n == 0 else "%s-%d" % (base, n))
            seen[base] = n + 1
    return out


LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)|<img[^>]*src=\"([^\"]+)\"")
for doc in DOCS:
    if not os.path.exists(os.path.join(ROOT, doc)):
        continue
    bad = []
    for match in LINK.finditer(prose(read(doc))):
        target = match.group(1) or match.group(2)
        if re.match(r"[a-z]+:", target):
            continue
        file_part, _, frag = target.partition("#")
        path = os.path.normpath(os.path.join(os.path.dirname(doc), file_part)) if file_part else doc
        if not os.path.exists(os.path.join(ROOT, path)):
            bad.append(target)
        elif frag and path.endswith(".md") and frag not in anchors(path):
            bad.append(target)
    ok("1.163.1: every link, picture and anchor of %s exists" % doc, not bad, bad)

for en, it in PAIRS:
    heads = lambda p: [len(m.group(1)) for m in re.finditer(r"^(#{1,6})\s", prose(read(p)), re.M)]
    ok("1.163.1: %s and %s have the same headings" % (en, it), heads(en) == heads(it), (len(heads(en)), len(heads(it))))
    pics = lambda p, lang: sorted(re.findall(r"images/([a-z-]+)-%s\.jpg" % lang, read(p)))
    ok("... and the same pictures", pics(en, "en") == pics(it, "it") and pics(en, "en"), (pics(en, "en"), pics(it, "it")))
    count = lambda p: len(re.findall(r"\]\(#", read(p)))
    ok("... and the same number of links inside the page", count(en) == count(it), (count(en), count(it)))

codes = re.findall(r'\{ code: "(\w+)"', read("frontend/src/app/02-i18n.js"))
ok("1.173.0: the dashboard offers Dutch, Czech, Japanese and Turkish", all(c in codes for c in ("nl", "cs", "ja", "tr")), codes)
ok("1.173.0: ... each with a dictionary file and a backend language", all(os.path.exists(os.path.join(ROOT, "frontend/src/i18n", c + ".json")) and '"%s"' % c in re.search(r"LANGUAGES = \(.*\)", read("backend/texts.py")).group(0) for c in ("nl", "cs", "ja", "tr")))

sys.exit(1 if FAILS else 0)
