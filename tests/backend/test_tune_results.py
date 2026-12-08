"""Release 1.181.0: backend/tune_results.py: Shake&Tune's results read from the console, kept in tune_results.json,
and the names of its PNG graphs. No network, no Flask."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "..", "backend"))
import tune_results as tr  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (("   -> " + str(extra)[:400]) if (extra != "" and not cond) else ""), flush=True)


X_BEST = ["X axis frequency profile generation...", "    -> Best shaper: MZV @ 54.2 Hz (with a damping ratio of 0.080)"]
Y_TWO = ["Y axis frequency profile generation...", "-> For performance: MZV @ 50.0 Hz (with a damping ratio of 0.070)", "-> For low vibrations: EI @ 61.4 Hz (with a damping ratio of 0.090)"]
BELTS = ["Belts estimated similarity: 93.4%", "Mechanical health: Excellent"]
SPEEDS = ["Lowest vibrations speeds (2 ranges sorted from best to worse):", "1: 92.0 to 118.0 mm/s", "2: 40.0 to 55.5 mm/s", "plain line"]

one = tr.parse(["G28"] + X_BEST)
check("1.181.0: one axis with «Best shaper»", len(one) == 1 and one[0]["axis"] == "x" and one[0]["best"] == {"type": "mzv", "freq": 54.2} and one[0]["performance"] is None and one[0]["damping"] == 0.08 and one[0]["kind"] == "shaper", one)
two = tr.parse(Y_TWO)
check("1.181.0: «For performance» + «For low vibrations»: best = low vibrations, performance kept, its damping", len(two) == 1 and two[0]["best"] == {"type": "ei", "freq": 61.4} and two[0]["performance"] == {"type": "mzv", "freq": 50.0, "damping": 0.07} and two[0]["damping"] == 0.09, two)
both = tr.parse(["a\n" + "\n".join(X_BEST), *BELTS, *SPEEDS, *Y_TWO])
check("1.181.0: belts and vibrations lines, in the order said; a message with several lines", [r["kind"] for r in both] == ["shaper", "belts", "vibrations", "shaper"] and both[1]["similarity"] == 93.4 and both[1]["health"] == "Excellent" and both[2]["good_speeds"] == [[92.0, 118.0], [40.0, 55.5]], both)
check("1.181.0: a result line without the axis header before it is ignored", tr.parse(["-> Best shaper: MZV @ 54.2 Hz (with a damping ratio of 0.080)"]) == [])

with tempfile.TemporaryDirectory() as folder:
    store = tr.Store(folder)
    first = store.merge(tr.parse(X_BEST))
    second = store.merge(tr.parse(X_BEST))
    check("1.181.0: merging the same lines twice stores one, with its first time", len(second) == 1 and second[0]["time"] == first[0]["time"], second)
    run_b = ["X axis frequency profile generation...", "-> Best shaper: EI @ 60.0 Hz (with a damping ratio of 0.090)"]
    store.merge(tr.parse(X_BEST + run_b))
    again = store.merge(tr.parse(X_BEST + run_b + X_BEST))
    check("1.181.0: A, B, A again: the repeat is the newest", [r["best"]["type"] for r in again if r["axis"] == "x"] == ["mzv", "ei", "mzv"], again)
    check("1.181.0: the same console read again adds nothing", len(store.merge(tr.parse(X_BEST + run_b + X_BEST))) == 3)
    store.merge(tr.parse(Y_TWO + BELTS))
    check("1.181.0: after the console is empty the stored results are still returned", [r["kind"] for r in store.merge([])] == ["shaper"] * 4 + ["belts"] and len(tr.Store(folder).read()) == 5, [(r["kind"], r.get("axis")) for r in store.read()])
    many = [{"tool": "shaketune", "kind": "belts", "similarity": float(n), "health": "", "time": 1.0} for n in range(30)]
    kept = store.merge(many)
    check("1.181.0: the last 20 of each kind", [r["kind"] for r in kept].count("belts") == 20 and kept[-1]["similarity"] == 29.0 and [r["kind"] for r in kept].count("shaper") == 4, len(kept))
    again = store.merge([dict(one, time=2.0) for one in many])
    check("1.184.1: more results of one kind than are kept, read again: nothing is added and the times stay", again == kept and tr.Store(folder).read() == kept, [(r["similarity"], r["time"]) for r in again if r["kind"] == "belts"][:3])
    open(os.path.join(folder, tr.FILE), "w").write("not json")
    check("1.181.0: a damaged file reads as no results", tr.Store(folder).read() == [])
    os.makedirs(os.path.join(folder, "input_shaper"))
    for name, when in (("shaper_calibration_x_old.png", 100), ("shaper_calibration_x_new.png", 200), ("notes.txt", 300)):
        open(os.path.join(folder, "input_shaper", name), "w").write("x")
        os.utime(os.path.join(folder, "input_shaper", name), (when, when))
    pics = tr.pictures(folder)
    check("1.181.0: the PNG names, newest first, only PNG; a missing folder is empty", pics["shaper"] == ["shaper_calibration_x_new.png", "shaper_calibration_x_old.png"] and pics["belts"] == [], pics)

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
