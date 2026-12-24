"""The documents link only to what exists: files, pictures and #anchors (GitHub's way of naming a heading), and the Italian
documents follow the English ones (same headings count, same pictures, same links). Usage: python3 tests/test_docs.py"""
import fnmatch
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

# 1.201.19: what leaves the Raspberry (finding 61). Every service that can get something is in the guide's table, and the
# four that get a picture of the camera say so.
PICTURES = re.findall(r'"(\w+)"', re.search(r"^PICTURE_CHANNELS = \((.*)\)", read("notifier/klippeye_notifier.py"), re.M).group(1))
SERVICES = re.findall(r'"(\w+)":', re.search(r"^READY = \{(.*)\}", read("backend/notify_channels.py"), re.M).group(1))
NAMES = {"telegram": "Telegram", "discord": "Discord", "email": "e-mail", "pushover": "Pushover", "gotify": "Gotify"}
for doc, title, photo, ai in (("docs/GUIDE.md", "### What leaves the Raspberry", "a picture", "AI service"),
                              ("docs/GUIDA.md", "### Cosa esce dal Raspberry", "una foto", "servizio di IA")):
    rows = [line for line in read(doc).split(title, 1)[1].split("\n## ", 1)[0].splitlines() if line.startswith("|")]
    table = "\n".join(rows)
    missing = [n for n in list(NAMES.values()) + ["ntfy", "Firebase", "MQTT", "GitHub", ai] if n not in table]
    ok("1.201.19: %s names everything that gets something from the Raspberry" % doc, not missing and set(SERVICES) <= set(NAMES), (missing, SERVICES))
    silent = [NAMES[k] for k in PICTURES if not any(NAMES[k] in row and photo in row for row in rows)]
    ok("... and says which get a picture", len(PICTURES) == 4 and not silent, silent)

# nobody says «no picture leaves» without saying that the notifications may carry one
ABSOLUTE = re.compile(r"(no picture|nothing)[^.|]{0,30}leaves the Raspberry|sends nothing to the internet|"
                      r"(nessuna foto|non (esce|va))[^.|]{0,40}(dal Raspberry|su internet)", re.I)
SAYS = DOCS + ["ml/LEGGIMI.md", "backend/monitor_config.py", "frontend/src/app/59h-ai-monitor-settings.js",
               "frontend/src/app/59j-help.js", "frontend/src/i18n/it.json"]
bad = ["%s: %s" % (path, part.strip()[:90]) for path in SAYS
       for part in re.split(r"\n\s*\n|\n(?=[|\-*])" if path.endswith(".md") else r"\n", read(path))
       if ABSOLUTE.search(" ".join(part.split())) and "Telegram" not in part]
ok("1.201.19: nobody says that no picture leaves without the notifications' exception", not bad, bad)

# ml/ (findings 77)
version = re.search(r'"version": "([\d-]+)"', read("models/base/model.json")).group(1)
notes = read("ml/TRAINING-NOTES.md")
ok("1.201.19: the training notes start from the model in use", version in notes and notes.index(version) < notes.index("## Colab"), version)
for page, book in (("ml/README.md", "ml/KlippEye_local_model.ipynb"), ("ml/LEGGIMI.md", "ml/KlippEye_modello_locale.ipynb")):
    ok("1.201.19: %s links %s" % (page, book), "blob/main/" + book in read(page) and os.path.exists(os.path.join(ROOT, book)))
english = read("ml/KlippEye_local_model.ipynb")
ok("... and the English one is in English", not re.search(r"\b(della|stampa|foto|nessuna|caricato|quando)\b", english))

codes = re.findall(r'\{ code: "(\w+)"', read("frontend/src/app/02-i18n.js"))
ok("1.173.0: the dashboard offers Dutch, Czech, Japanese and Turkish", all(c in codes for c in ("nl", "cs", "ja", "tr")), codes)
ok("1.173.0: ... each with a dictionary file and a backend language", all(os.path.exists(os.path.join(ROOT, "frontend/src/i18n", c + ".json")) and '"%s"' % c in re.search(r"LANGUAGES = \(.*\)", read("backend/texts.py")).group(0) for c in ("nl", "cs", "ja", "tr")))

# The notes for Claude name only files that exist (a data file of the printer is written with its folder or is a .json), and
# every pattern under `paths:` matches something: a note that matches nothing never loads, and nobody would notice.
FILES = [os.path.relpath(os.path.join(folder, name), ROOT).replace(os.sep, "/") for folder, _dirs, names in os.walk(ROOT)
         if not re.search(r"/(\.git|\.work)(/|$)", folder) for name in names]
RULES = [f for f in FILES if re.fullmatch(r"\.claude/rules/[^/]+\.md", f)]
for note in ["CLAUDE.md", "docs/superpowers/STATUS.md"] + sorted(RULES):
    text = read(note)
    names = set(re.findall(r"`(?:python3 |bash )?([\w./*-]+\.(?:py|js|md|css|kt|sh|yml|txt))\b[^`]*`", prose(text)))
    bad = sorted(n for n in names if not any(fnmatch.fnmatch("/" + f, "*/" + n) for f in FILES))
    ok("1.201.22: every file %s names exists" % note, not bad and names, bad)
    patterns = re.findall(r'^  - "(.+)"$', text.split("\n---\n")[0], re.M) if note in RULES else ["CLAUDE.md"]
    bad = [p for p in patterns if not any(fnmatch.fnmatch(f, p.replace("**/", "*")) for f in FILES)]
    ok("... and every path that loads it matches something", patterns and not bad, bad)
ok("1.201.22: CLAUDE.md, loaded whole in every session, stays within 200 lines", len(read("CLAUDE.md").splitlines()) <= 200)
ok("... and names every note in .claude/rules/", RULES and all("`%s`" % os.path.basename(r) in read("CLAUDE.md") for r in RULES), RULES)

sys.exit(1 if FAILS else 0)
