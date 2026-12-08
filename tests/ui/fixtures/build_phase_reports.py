"""Builds the two verify-*.json fixtures of tests/ui/phase_correction_test.py from the plugin's own demo report
(klipper-phase-correction, web/demo/verify.json), which has the measured rows but no `by_arm` summary.
The summary is computed the way the plugin's verify.py (compare, total) and metrics.py do it; the rows are left out.
Usage: build_phase_reports.py <verify.json of the plugin> <output folder>"""
import json, math, os, sys

T95 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228)


def ci(lr):  # geometric mean change and its 95 % t interval over the blocks
    n = len(lr)
    mean = sum(lr) / n
    half = T95[n - 2] * math.sqrt(sum((x - mean) ** 2 for x in lr) / (n - 1)) / math.sqrt(n)
    return math.exp(mean) - 1, [math.exp(mean - half) - 1, math.exp(mean + half) - 1]


def log_avg(speeds, ys):  # mean over ln(speed), trapezoids
    a = sum((y0 + y1) / 2 * math.log(v1 / v0) for (v0, y0), (v1, y1) in zip(zip(speeds, ys), zip(speeds[1:], ys[1:])))
    return a / math.log(speeds[-1] / speeds[0])


def compare(rows, stepper, metric):
    val = {(r["rep"], r["speed"], r["dir"], r["arm"]): r[metric] for r in rows if r["stepper"] == stepper}
    speeds = sorted({r["speed"] for r in rows})
    reps = sorted({r["rep"] for r in rows})
    pair = lambda rep, v: [(val[(rep, v, d, "off")], val[(rep, v, d, "on")]) for d in (-1, 1) if (rep, v, d, "off") in val and (rep, v, d, "on") in val]
    cells = []
    for v in speeds:
        lr = [sum(math.log(y / x) for x, y in pair(k, v)) / len(pair(k, v)) for k in reps if pair(k, v)]
        mean = lambda i: sum(p[i] for k in reps for p in pair(k, v)) / sum(len(pair(k, v)) for k in reps)
        change, band = ci(lr)
        cells.append({"speed": v, "off_um": mean(0), "on_um": mean(1), "change": change, "ci": band})
    offs, ons, lr = [], [], []
    for k in reps:
        off = log_avg(speeds, [sum(p[0] for p in pair(k, v)) / len(pair(k, v)) for v in speeds])
        on = log_avg(speeds, [sum(p[1] for p in pair(k, v)) / len(pair(k, v)) for v in speeds])
        offs.append(off), ons.append(on), lr.append(math.log(on / off))
    change, band = ci(lr)
    worst, best = max(cells, key=lambda c: c["change"]), min(cells, key=lambda c: c["change"])
    pick = lambda c: {k: c[k] for k in ("speed", "change")}
    overall = math.exp(sum(math.log(1 + c["change"]) for c in cells) / len(cells)) - 1  # close to the plugin's mean over blocks
    return {"cells": cells, "overall": overall, "worst": pick(worst), "best": pick(best),
            "total": {"change": change, "ci": band, "off_um": sum(offs) / len(offs), "on_um": sum(ons) / len(ons)}}


def report(demo, session, steppers, tables):
    rows = [r for r in demo["rows"] if r["stepper"] in steppers]
    out = {k: v for k, v in demo.items() if k not in ("rows", "demo")}
    out.update(session=session, tables_id=tables, meta=dict(demo["meta"], time=session[:4] + "-" + session[4:6] + "-" + session[6:8] + " " + session[9:11] + ":" + session[11:13] + ":" + session[13:15]),
               by_arm={"on": {s: {m: compare(rows, s, m) for m in ("disp_harm", "disp_band")} for s in steppers}})
    return out


if __name__ == "__main__":
    demo = json.load(open(sys.argv[1]))
    # the older report covers both motors, the newer one only stepper_x (a verification of one motor)
    for session, steppers in (("20261205-210649", ["stepper_x", "stepper_y"]), ("20261206-090000", ["stepper_x"])):
        with open(os.path.join(sys.argv[2], "verify-%s.json" % session), "w") as f:
            json.dump(report(demo, session, steppers, {s: demo["tables_id"][s] for s in steppers}), f, indent=1)
