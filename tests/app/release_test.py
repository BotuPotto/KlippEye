"""Tests of ci/release.py (when a release gets its vX.Y.Z tag) on throw-away git repositories. Usage: python3 release_test.py"""
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "ci"))
import release  # noqa: E402

FAILS = []


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" and not cond else ""))


def sh(cwd, *args):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def world():
    """A bare "GitHub" origin and a clone, like the checkout of the workflow."""
    base = tempfile.mkdtemp(prefix="release-test-")
    origin, work = os.path.join(base, "origin.git"), os.path.join(base, "work")
    sh(base, "git", "init", "-q", "--bare", "-b", "main", origin)
    sh(base, "git", "clone", "-q", origin, work)
    for key, value in (("user.name", "t"), ("user.email", "t@t")):
        sh(work, "git", "config", key, value)
    return work


def commit(work, files, message):
    for path, text in files.items():
        full = os.path.join(work, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        open(full, "w").write(text)
    sh(work, "git", "add", "-A")
    sh(work, "git", "commit", "-q", "-m", message)
    sh(work, "git", "push", "-q", "origin", "HEAD:main")
    sh(work, "git", "fetch", "-q", "origin")
    return sh(work, "git", "rev-parse", "HEAD")


CHANGELOG = "# Changelog\n\n## 1.1.0\n\n* New thing.\n* Other thing.\n\n## 1.0.0\n\n* First.\n"

# --- a plain release: tested commit = tip
w = world()
a = commit(w, {"VERSION": "1.0.0\n", "CHANGELOG.md": CHANGELOG}, "first")
d = release.decide(w, a)
ok("tests passed on the tip: tag v1.0.0 on it", d["tag"] and d["version"] == "1.0.0" and d["sha"] == a, d)
ok("... the notes are the CHANGELOG section of that release", d["notes"] == "* First.", d.get("notes"))
release.main(["--tested-sha", a, "--repo", w])
ok("main(): the annotated tag is created and pushed to GitHub", sh(w, "git", "ls-remote", "--tags", "origin") .count("refs/tags/v1.0.0") >= 1 and sh(w, "git", "cat-file", "-t", "v1.0.0") == "tag")
d = release.decide(w, a)
ok("once tagged: not again (VERSION must be raised for a new release)", not d["tag"] and "already exists" in d["reason"], d)

# --- the same VERSION in a later commit: no second tag
b = commit(w, {"README.md": "x\n"}, "docs")
d = release.decide(w, b)
ok("a later commit with the same VERSION is not tagged", not d["tag"] and "already exists" in d["reason"], d)

# --- a newer change than the tested commit: its own tests decide
c = commit(w, {"VERSION": "1.1.0\n", "backend.py": "x\n"}, "1.1.0")
d = release.decide(w, b)
ok("changes newer than the tested commit (not only apk/): no tag now", not d["tag"] and "newer than the tested commit" in d["reason"], d)
d = release.decide(w, c)
ok("their tests passed: tag v1.1.0, with its notes", d["tag"] and d["version"] == "1.1.0" and d["notes"] == "* New thing.\n* Other thing.", d)

# --- 1.197.2: a notes-only commit runs no Tests, so it must not stop the code release from being tagged
w = world()
t = commit(w, {"VERSION": "1.5.0\n"}, "1.5.0")
n = commit(w, {"CLAUDE.md": "notes\n", ".claude/rules/r.md": "x\n", "docs/superpowers/plans/p.md": "x\n", "docs/audits/a.md": "x\n"}, "notes")
d = release.decide(w, t)
ok("1.197.2: a notes-only commit after the tested one: still tagged", d["tag"] and d["sha"] == n, d)
yml = open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".github/workflows/tests.yml")).read()
ignored = set(re.search(r"paths-ignore: \[(.*?)\]", yml).group(1).replace("'", "").replace("**", "").replace(" ", "").split(","))
ok("1.197.2: release.NO_TESTS is tests.yml's paths-ignore plus apk/", set(release.NO_TESTS) == ignored | {"apk/"}, (release.NO_TESTS, ignored))

# --- a release with a new Android app: the tag waits for the app workflow's commit
w = world()
commit(w, {"VERSION": "1.0.0\n", "android/VERSION": "1.0.0\n", "apk/version.json": json.dumps({"version": "1.0.0"})}, "first")
m = commit(w, {"VERSION": "1.2.0\n", "android/VERSION": "1.1.0\n", "android/app.kt": "new\n"}, "merge 1.2.0 with app 1.1.0")
d = release.decide(w, m)
ok("android/VERSION newer than the built app: the tag waits for the Android app workflow", not d["tag"] and "not built yet" in d["reason"], d)
apk = commit(w, {"apk/version.json": json.dumps({"version": "1.1.0"}), "apk/KlippEye.apk": "binary\n"}, "Android app 1.1.0")
d = release.decide(w, m)
ok("after the app commit (only apk/ changed since the tested merge): tag v1.2.0 on the app commit", d["tag"] and d["sha"] == apk and d["version"] == "1.2.0", d)
d = release.decide(w, "0" * 40)
ok("an unknown tested commit: no tag", not d["tag"], d)

# --- a minor of three digits (1.119.0) is a release number: until 1.120.0 it was refused, and no tag followed 1.94.0
w = world()
y = commit(w, {"VERSION": "1.119.0\n", "CHANGELOG.md": "# Changelog\n\n## 1.119.0\n\n* Three digits.\n"}, "1.119.0")
d = release.decide(w, y)
ok("VERSION 1.119.0: tagged, with its notes", d["tag"] and d["version"] == "1.119.0" and d["notes"] == "* Three digits.", d)

# --- a broken VERSION is never tagged
w = world()
x = commit(w, {"VERSION": "development\n"}, "x")
d = release.decide(w, x)
ok("VERSION without a release number: no tag", not d["tag"] and "release number" in d["reason"], d)
release.main(["--tested-sha", x, "--repo", w])
ok("main() with nothing to tag ends without error and without tags", sh(w, "git", "tag") == "")

# --- 1.155.0: the release waits for "Tests" and the "Android app" workflow only, so every test must be a job of Tests
workflows = os.path.join(ROOT, ".github", "workflows")
tests_yml = open(os.path.join(workflows, "tests.yml")).read()
ok("1.155.0: the end-to-end test is a job of Tests (a release waits for it), not a workflow of its own",
   "\n  e2e:\n" in tests_yml and sorted(os.listdir(workflows)) == ["app.yml", "release.yml", "tests.yml"], sorted(os.listdir(workflows)))

# --- 1.201.22: tests/ui/run_all.sh shares the browser tests out by their minutes (run here with a python3 that does nothing)
UI = os.path.join(ROOT, "tests", "ui")
browser = sorted(f[:-3] for f in os.listdir(UI) if f.endswith("_test.py"))
minutes = {name: int(m) for name, m in re.findall(r"(\w+_test):(\d+)", open(os.path.join(UI, "run_all.sh")).read())}
stand_in = tempfile.mkdtemp(prefix="release-test-")
with open(os.path.join(stand_in, "python3"), "w") as f:
    f.write("#!/bin/sh\n")
os.chmod(os.path.join(stand_in, "python3"), 0o755)
of = re.search(r"UI_SHARD: \$\{\{ matrix\.shard \}\}(/\d+)", tests_yml).group(1)
parts = [re.findall(r"^ok +(\w+)", subprocess.run(["bash", os.path.join(UI, "run_all.sh"), stand_in], capture_output=True, text=True,
                    env=dict(os.environ, PATH=stand_in + os.pathsep + os.environ["PATH"], UI_SHARD=k + of)).stdout, re.M)
         for k in re.search(r"shard: \[(.+)\]", tests_yml).group(1).split(", ")]
ok("1.201.22: each browser test runs in one of the parts of tests.yml, and only in one", sorted(sum(parts, [])) == browser, parts)
load = [sum(minutes.get(name, 1) for name in part) for part in parts]
ok("... the parts take the same time, a minute more or less, and every test with its minutes written exists",
   minutes and set(minutes) <= set(browser) and max(load) - min(load) <= 1, (load, sorted(set(minutes) - set(browser))))

print("FAILS:", FAILS if FAILS else "none")
sys.exit(1 if FAILS else 0)
