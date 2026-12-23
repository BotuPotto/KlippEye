#!/usr/bin/env python3
"""
Translation helpers for the dashboard (see app/02-i18n.js).

    python3 tools/i18n.py check                     every tx()/txc() text has an Italian translation; lists Italian texts left outside tx();
                                                    every other src/i18n/<lang>.json has the same texts and placeholders
    python3 tools/i18n.py extract src/app/FILE.js   prints the visible string literals of a file as a JSON object {"text": ""}
    python3 tools/i18n.py apply src/app/FILE.js MAP.json
                                                    MAP = {"original text": "English text"}: every literal "original text" in FILE
                                                    becomes tx("English text") and src/i18n/it.json gets "English text": "original text".
                                                    A value of null leaves that literal alone (it is not shown to people).

`check` exits with 1 when a translation is missing or a visible literal outside tx() is not in tools/i18n-allowed.txt, so the tests can use it.
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
IT = os.path.join(ROOT, "src", "i18n", "it.json")
BACKEND = os.path.join(os.path.dirname(ROOT), "backend", "klippeye_backend.py")
ALLOWED = os.path.join(HERE, "i18n-allowed.txt")   # 1.198.14: literals that look like text but are not translated on purpose
AI_VERDICT = os.path.join(os.path.dirname(ROOT), "backend", "ai_verdict.py")   # 1.196.3: bt() texts moved here
NOTIFIER = os.path.join(ROOT, "..", "notifier", "klippeye_notifier.py")
BACKEND_PARTS = [os.path.join(os.path.dirname(ROOT), "backend", name + ".py") for name in ("monitor", "routes_monitor", "routes_camera", "routes_updates")]   # 1.198.23: and here
MONITOR_CONFIG = os.path.join(os.path.dirname(ROOT), "backend", "monitor_config.py")   # 1.198.23: the thresholds' names and notes

# 1.201.15: the three kinds of quotes, in one pass so a quote inside another string opens nothing
LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|`((?:[^`\\\n]|\\.)*)`')
CALL = re.compile(r'\btx[n]?\(\s*"((?:[^"\\\n]|\\.)*)"|\btxc\(\s*"((?:[^"\\\n]|\\.)*)"\s*,\s*"((?:[^"\\\n]|\\.)*)"')
ITALIAN = re.compile(r"[àèéìòùÀÈÌÒÙ]|\b(il|lo|la|gli|le|di|da|del|della|delle|dei|per|con|non|che|una|uno|sono|questo|questa|alla|al|nel|nella|dal|dalla|più|stampa|stampante|"
                     r"attiva|attivo|salva|annulla|chiudi|apri|riavvia|aggiorna|impostazioni|file|cartella|errore|spegni|accendi|tutto|nessun|nessuno|ancora|"
                     r"scegli|scrivi|tocca|premi|leggo|riprova|pronto|riavvio|velocità|ventola|ventole|temperatura|piatto|ugello|asse|assi|camera|monitor|"
                     r"soglie|aggiornamenti|sistema|controllo|calibrazioni|calibrazione|indirizzi|notifiche|accesso|lingua|si|sì|no)\b"
                     r"|(?<![-\w.])(avviso|avvisi|nota|note|voce|voci|precedente|predefinito|foto/s|esito)(?![-\w])", re.I)   # 1.201.15: not inside a class name

# 1.201.15: forms that were there once: the other form of address, European Portuguese, two broken Turkish words
NEVER = {"cs": r"\b(zkuste|jste|vaš\w*)\b", "tr": r"\b(tutun|başlatın|çalıştırın)\b|kafasıa|kafası başı|başlatca",
         "pt": r"\b(consola|definições|ecrã|ficheiro\w*|guardad\w*|est(á|ão) a (?!(cor|par|melhor|maior|menor)\b)\w+(ar|er|ir))\b"}


def strip_comments(src):
    src = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), src, flags=re.S)
    return re.sub(r"(?m)^(\s*)//.*$", r"\1", src)


def unescape(text):
    try:
        return json.loads('"' + text + '"')
    except ValueError:
        return text


def visible(text):
    """A string literal that looks like text for people (not a class name, path, key, G-code or SVG path)."""
    if not re.search(r"[A-Za-zÀ-ú]{2}", text):
        return False
    if re.fullmatch(r"[MmLlHhVvCcSsQqTtAaZz0-9 .,-]+", text):   # SVG path
        return False
    if re.search(r"__|--|^(Escape|Enter|Tab|Content-Type|currentColor)$", text):
        return False                                            # BEM class names, key names, headers
    if ITALIAN.search(text):
        return True
    core = text.strip()
    if re.fullmatch(r"[A-ZÀ-Ú][a-zà-ú]+", core):                 # one capitalised word: "Home", "Download"
        return True
    if " " not in core:
        return False                                            # keys, ids, classes, paths, URLs
    if re.fullmatch(r"[a-z0-9_\[\]/.:-]+(\s+[a-z0-9_\[\]/.:-]+)*", core):
        return False                                            # CSS/Tailwind classes
    if re.fullmatch(r"[A-Z0-9_]+(\s+[A-Z0-9_=.%{}$-]+)*", core):
        return False                                            # G-code commands
    if re.search(r"var\(--|[{};]|^[.#\[]|\b(rgba?|translate|cubic-bezier)\(", core):
        return False                                            # CSS values and selectors
    return True


def load_it():
    try:
        with open(IT, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def save_it(table):
    with open(IT, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(table.items())), f, ensure_ascii=False, indent=1)
        f.write("\n")


def extract(path):
    src = strip_comments(read(path))
    seen = {}
    for m in LITERAL.finditer(src):
        before = src[max(0, m.start() - 3):m.start()]
        if re.search(r"\btx[n]?\($|txc\($", before):
            continue
        text = unescape(next(g for g in m.groups() if g is not None))
        if visible(text):
            seen.setdefault(text, "")
    print(json.dumps(seen, ensure_ascii=False, indent=1))


def js_string(text):
    return json.dumps(text, ensure_ascii=False)


def apply(path, mapping_path):
    with open(mapping_path, encoding="utf-8") as f:
        mapping = json.load(f)
    src = read(path)
    table = load_it()
    done, missing = 0, []
    for original, english in mapping.items():
        if english is None:
            continue
        key = english if isinstance(english, str) else english[0] + "|" + english[1]
        if key in table and table[key] != original:
            raise SystemExit("conflict: %r is already the translation of %r, not %r: use tc(context, text)" % (key, table[key], original))
        call = ("tx(%s)" % js_string(english)) if isinstance(english, str) else ("txc(%s, %s)" % (js_string(english[0]), js_string(english[1])))
        count = 0
        for quoted in (js_string(original), "'" + original.replace("'", "\\'") + "'"):
            pattern = re.compile(r'(?<![\w$.])' + re.escape(quoted))
            src, n = pattern.subn(lambda m, call=call: call, src)
            count += n
        if count == 0:
            missing.append(original)
            continue
        table[key] = original
        done += count
    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    save_it(table)
    print("%s: %d literals translated, %d texts in it.json" % (os.path.basename(path), done, len(table)))
    for text in missing:
        print("  not found (written differently?):", repr(text))


def backend_texts():
    """The texts the backend sends for the dashboard to show (names and explanations of the monitor thresholds)."""
    try:
        src = read(BACKEND)
        config = read(MONITOR_CONFIG)
    except OSError:
        return []
    start, end = config.find("CONFIG_GROUPS = ["), config.find("SPEC_BY_KEY")
    schema = [unescape(m.group(2)) for m in re.finditer(r'"(title|note|label|help)":\s*"((?:[^"\\]|\\.)*)"', config[start:end]) if m.group(2)]
    # and the messages the backend translates itself with bt("English text", lang) (or marks with btn())
    for part in [AI_VERDICT, NOTIFIER] + BACKEND_PARTS:
        try:
            src += "\n" + read(part)
        except OSError:
            pass
    calls = [unescape(m.group(1)) for m in re.finditer(r'\bbtn?\(\s*"((?:[^"\\]|\\.)*)"', strip_python_comments(src))]
    return schema + calls


def strip_python_comments(src):
    return re.sub(r"(?m)^\s*#.*$", "", src)


def lost_space(key, text):
    """A space at one end of the English text that the translation no longer has (more space is fine: French « : »)."""
    return (key[:1].isspace() and not text[:1].isspace()) or (key[-1:].isspace() and not text[-1:].isspace())


def check():
    table = load_it()
    used, missing, left = set(), [], []
    for key in backend_texts():
        used.add(key)
        if key not in table:
            missing.append(("klippeye_backend.py", key))
    for path in sorted(glob.glob(os.path.join(ROOT, "src", "app", "*.js"))):
        src = strip_comments(read(path))
        for m in CALL.finditer(src):
            key = unescape(m.group(1)) if m.group(1) is not None else unescape(m.group(2)) + "|" + unescape(m.group(3))
            used.add(key)
            if key not in table:
                missing.append((os.path.basename(path), key))
        for m in LITERAL.finditer(src):
            before = src[max(0, m.start() - 3):m.start()]
            if re.search(r"\btx[n]?\($|txc\($|, $", before) and re.search(r"\btx[cn]?\(", src[max(0, m.start() - 40):m.start()]):
                continue
            text = unescape(next(g for g in m.groups() if g is not None))
            if visible(text) and text not in used:
                left.append((os.path.basename(path), text))
    try:
        allowed = {json.loads(line) for line in read(ALLOWED).splitlines() if line}   # one JSON string per line
    except OSError:
        allowed = set()
    fresh = sorted({text for _, text in left} - allowed)   # a new visible literal outside tx() fails the check
    unused = sorted(set(table) - used)
    print("%d texts in tx()/txc(), %d Italian translations, %d missing, %d unused, %d literals outside tx() that might be text (list: check -v)" % (len(used), len(table), len(missing), len(unused), len(left)))
    for name, key in missing:
        print("  MISSING  %s: %r" % (name, key))
    for key in unused:
        print("  unused   %r" % key)
    for text in fresh:
        print("  NOT TRANSLATED  %r: put it in tx(), or in tools/i18n-allowed.txt if it is not text for people" % text)
    if "-v" in sys.argv:
        for name, text in left:
            print("  left     %s: %r" % (name, text))
    # 1.86: every other language has the same texts as Italian, with the same {placeholders}
    others = 0
    for key in table:
        if lost_space(key, table[key]):
            others += 1
            print("  SPACE    it: %r -> %r" % (key, table[key]))
    for path in sorted(glob.glob(os.path.join(ROOT, "src", "i18n", "*.json"))):
        lang = os.path.basename(path)[:-5]
        if lang == "it":
            continue
        with open(path, encoding="utf-8") as f:
            other = json.load(f)
        lacking = [key for key in table if key not in other]
        extra = [key for key in other if key not in table]
        wrong = [key for key in table if key in other and sorted(re.findall(r"\{\w+\}", key)) != sorted(re.findall(r"\{\w+\}", other[key]))]
        # 1.201.15: a text glued to another keeps its space (Japanese and Chinese write none)
        glued = [] if lang in ("ja", "zh") else [key for key in table if key in other and lost_space(key, other[key])]
        for key in glued:
            print("  SPACE    %s: %r -> %r" % (lang, key, other[key]))
        print("%s: %d translations, %d missing, %d extra, %d with other {placeholders}" % (lang, len(other), len(lacking), len(extra), len(wrong)))
        for key in lacking:
            print("  MISSING  %s: %r" % (lang, key))
        for key in extra:
            print("  extra    %s: %r" % (lang, key))
        for key in wrong:
            print("  PLACEHOLDERS  %s: %r -> %r" % (lang, key, other[key]))
        banned = [key for key in other if lang in NEVER and re.search(NEVER[lang], other[key], re.I)]
        for key in banned:
            print("  WORDING  %s: %r -> %r" % (lang, key, other[key]))
        others += len(lacking) + len(wrong) + len(glued) + len(banned)
    return 1 if missing or others or fresh else 0


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "check":
        sys.exit(check())
    if len(sys.argv) == 3 and sys.argv[1] == "extract":
        extract(sys.argv[2])
        sys.exit(0)
    if len(sys.argv) == 4 and sys.argv[1] == "apply":
        apply(sys.argv[2], sys.argv[3])
        sys.exit(0)
    print(__doc__)
    sys.exit(2)
