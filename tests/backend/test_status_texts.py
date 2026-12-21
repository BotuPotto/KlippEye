"""1.188.1: every status line the monitor can write (stats["status"] in the backend and monitor_core) has a pattern in
the dashboard's DETECTOR_STATUS_TEXTS, so it is shown in the page's language. No network, no Flask."""
import ast
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAILS = []


def check(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (("   -> " + str(extra)[:400]) if (extra != "" and not cond) else ""), flush=True)


def samples(node):
    """The strings an assigned value can give; every {…} or % hole becomes 12 (a sample value)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        return ["".join(p.value if isinstance(p, ast.Constant) else "12" for p in node.values)]
    if isinstance(node, ast.IfExp):
        return samples(node.body) + samples(node.orelse)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        out = []
        for left in samples(node.left):
            for tail in ("", ", no online AI"):  # the %s of the local model line is empty or that
                done = re.sub(r"%%|%[.\d]*[fd]", lambda m: "%" if m.group() == "%%" else "12", left)
                out.append(done.replace("%s", tail))
        return out
    return []


def is_stats_status(target):
    return (isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant) and target.slice.value == "status"
            and isinstance(target.value, ast.Attribute) and target.value.attr == "stats")


lines = set()
for name in ("backend/klippeye_backend.py", "backend/monitor.py", "backend/monitor_core.py"):
    tree = ast.parse(open(os.path.join(ROOT, name), encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(is_stats_status(t) for t in node.targets):
            got = samples(node.value)
            check("1.188.1: status assignment understood by the test (line %d of %s)" % (node.lineno, name), bool(got), ast.dump(node.value)[:200])
            lines.update(got)
        if name.endswith("monitor_core.py") and isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value == "status":
                    lines.update(samples(value))

js = open(os.path.join(ROOT, "frontend/src/app/55-ai-monitor.js"), encoding="utf-8").read()
block = js.split("const DETECTOR_STATUS_TEXTS = [", 1)[1].split("\n];", 1)[0]
patterns = [re.compile(m) for m in re.findall(r"^\s*\[/(.+)/,", block, re.M)]

check("1.188.1: the status lines were found in the backend", len(lines) >= 15 and "scanning" in lines and "stopped" in lines, sorted(lines))
for line in sorted(lines):
    check("1.188.1: status line has a pattern: " + line, any(p.search(line) for p in patterns))
check("1.188.1: the panel does not cut the status line", ".slice(0, 30)" not in js)

sys.path.insert(0, os.path.join(ROOT, "frontend", "tools"))
import i18n  # noqa: E402
check("1.196.3: i18n.py sees the bt() texts of ai_verdict.py", "No defect is sure enough (threshold {threshold}%)." in i18n.backend_texts())

print("\n%d failed" % len(FAILS))
raise SystemExit(1 if FAILS else 0)
