#!/usr/bin/env python3
"""
Tries Google's Gemini Decision 2 as the eye of the AI monitor, on pictures whose answer is known: one look a minute and,
when it suspects a failure, a second look at a new picture. It says how many failures it would have caught, how late,
and how many good prints it would have disturbed.

    python3 try_decision.py                  on the Raspberry, with the Gemini key saved in KlippEye's settings
    python3 try_decision.py --every 30       two looks a minute
    python3 try_decision.py --limit 3000     more questions in one go (the free plan gives 10,000 a day)

The pictures: 39 public ones of four other printers, from Hugging Face (PUBLIC), then the prints of this printer that the
person judged, the recordings first and then the answers to «How did the print go?». Google receives the pictures and
the questions below, nothing else. KlippEye's folder is only read, and the printer is never talked to.
Every answer is kept in ~/try_decision.jsonl: stopped with Ctrl+C or by the limit, it goes on from there the next time.
Standard library; the public pictures also need OpenCV, which KlippEye installs.
"""
import argparse
import base64
import hashlib
import http.client
import itertools
import json
import math
import os
import statistics
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"), os.path.expanduser("~/klippeye/backend")]
import access  # noqa: E402
import labelled_prints  # noqa: E402

URL = "https://generativelanguage.googleapis.com/v1beta/decisions"
VIEW = "This is the view of a camera watching a 3D printer. "
QUESTIONS = {
    "failing": {"type": "noul", "instructions": VIEW + "Is the print failing?", "criteria": {
        "true_description": "Filament tangled like spaghetti, loose strands in the air or piled on the bed or on the part, a nest or a "
                            "blob around the nozzle, or the part torn off the bed.",
        "false_description": "The print is going well, or nothing is printed yet. These are normal: the print head with its fan, wires "
                             "and tubes, the gantry, a skirt, a brim, a purge line, supports, visible infill, thin hairs, reflections, "
                             "objects around the printer."}},
    "kind": {"type": "choice", "instructions": VIEW + "What does it show?", "criteria": {
        "fine": "A print going well, or an empty bed.",
        "tangle": "Filament tangled like spaghetti, loose strands in the air or piled on the bed or on the part.",
        "detached": "The part torn off the bed, moved or fallen over.",
        "blob": "A nest or a blob of plastic around the nozzle.",
        "unclear": "A view too dark, blurred or covered to tell."}},
}
ASKED = hashlib.sha256(json.dumps(QUESTIONS).encode()).hexdigest()[:8]   # answers to other questions are not mixed with these
BLOCKED = ("safety", "prohibited_content", "blocklist", "image_safety", "content_blocked")
OUT = os.path.expanduser("~/try_decision.jsonl")
TOKENS_A_MINUTE = 45000   # the free plan gives 50,000
SUSPECT = 0.3             # from here on a second look is asked for
SECOND_AFTER = 20         # seconds from a look to its second one
RISE = 2.0                # in log-odds, over what the same print gave before: from 12% to 50%, or from 55% to 90%
MOST_LOOKS = 60           # of the good part of a print, spread evenly, and as many after the failure
RULES = (("one look", False, False), ("a second look too", True, False), ("... and a rise", True, True))
CUTS = (0.5, 0.7, 0.9)

HUB = "https://huggingface.co/datasets/"
FILMS = "v2thegreat/bambu-timelapse-dataset/resolve/d53baa782e6924d17cd1f689ab7272a479cbe3fc/train/timelapses/"   # CC BY 4.0
PHOTOS = ("DasKunststoffZentrumSKZ/Errors_Additive_Manufacturing_Plattform_Cam/resolve/"
          "ca192db90b68cd5df4f8a0adcd7dbb9c1b8699fa/images/")   # CC BY-SA 4.0
# 1 failed or 0 fine, the file and, for a film, which of its pictures
PUBLIC = """
1 test/Profile_220.0_0.8_80.0_0_60.0_0.2_0.0_(2)__5d780ba6-frame_00698.png
1 train/Profile_200.0_1.1_50.0_25_80.0_0.1_180.0_(1)__ebf843cc-frame_00908.png
1 train/Profile_215.0_1.0_70.0_50_40.0_0.2_0.0__00aa705d-frame_02216.png
1 test/Profile_200.0_1.0_70.0_100_40.0_-0.1_0.0__bbab286c-frame_01972.png
1 test/Profile_200.0_1.0_80.0_100_20.0_0.0_0.0__6269bb6e-frame_02791.png
1 train/Profile_210.0_1.0_80.0_0_80.0_0.0_180.0__0403d010-frame_04034.png
1 train/project-16-at-2025-10-21-09-17-cb544ecb__3f2baa6b-frame_01724.png
1 train/Profile_215.0_0.8_60.0_75_80.0_0.2_0.0__f04dda14-frame_01575.png
1 Similar-Ad-1223/video_2025-01-05_07-55-04.mp4 37
1 Similar-Ad-1223/video_2024-10-27_22-32-02.mp4 62
1 Similar-Ad-1223/video_2024-10-17_23-14-29.mp4 38
1 Similar-Ad-1223/video_2024-10-17_23-32-41.mp4 50
1 Borillion/video_2023-12-25_13-52-00.mp4 55
1 Borillion/video_2023-11-27_22-53-15.mp4 89
1 v2thegreat/video_2024-12-07_19-32-47.avi 84
1 Similar-Ad-1223/video_2024-08-29_04-52-55.mp4 497
0 train/Profile_220.0_0.8_80.0_0_60.0_0.2_0.0_(2)__996c6ab6-frame_00315.png
0 train/Profile_200.0_1.1_50.0_25_80.0_0.1_180.0_(1)__f81921f1-frame_00289.png
0 test/Profile_215.0_1.0_70.0_50_40.0_0.2_0.0__908ff9a6-frame_01944.png
0 val/Profile_200.0_1.0_70.0_100_40.0_-0.1_0.0__a5fece6d-frame_00396.png
0 train/Profile_200.0_1.0_80.0_100_20.0_0.0_0.0__b2367702-frame_00277.png
0 train/Profile_210.0_1.0_80.0_0_80.0_0.0_180.0__0ad2a28d-frame_03696.png
0 test/project-16-at-2025-10-21-09-17-cb544ecb__5a81caeb-frame_00544.png
0 train/Profile_215.0_0.8_60.0_75_80.0_0.2_0.0__745dde19-frame_00659.png
0 val/project-13-at-2026-02-10-09-05-0f936800__6b0c819e-frame_02607.png
0 train/Profile_220.0_1.2_80.0_25_40.0_-0.1_0.0__45b5277e-frame_03318.png
0 test/Profile_180.0_1.1_70.0_0_20.0_0.1_0.0__a8e10b9b-frame_03289.png
0 test/Profile_220.0_1.0_50.0_0_60.0_-0.2_180.0_(1)__ba2e512c-frame_36665.png
0 train/Profile_210.0_1.2_80.0_0_20.0_0.1_0.0__2c026c51-frame_03027.png
0 train/Profile_220.0_0.8_80.0_0_60.0_0.2_0.0__6336234b-frame_03944.png
0 val/Profile_220.0_1.0_60.0_50_40.0_0.0_0.0__9bc93f82-frame_03974.png
0 train/Profile_210.0_1.2_40.0_0_40.0_0.0_0.0__1e0657f8-frame_02762.png
0 val/Profile_210.0_1.2_40.0_0_40.0_0.2_0.0__8fc903c1-frame_02334.png
0 train/project-13-at-2025-10-21-09-17-0f936800__6b0c819e-frame_02607.png
0 train/Profile_205.0_0.8_70.0_100_60.0_0.1_0.0__eb197ac2-frame_02774.png
0 Borillion/video_2023-09-29_21-52-03.mp4 168
0 Borillion/video_2023-10-30_20-07-26.mp4 213
0 Similar-Ad-1223/video_2024-08-31_22-17-23.mp4 428
0 Similar-Ad-1223/video_2024-09-26_21-06-46.mp4 407
"""
too_many = []   # when Google said that a limit was reached


class Stop(Exception):
    """Going on would not help: the text says why."""


class Refused(Stop):
    def __init__(self, code, body):
        try:
            error = json.loads(body)["error"]
            self.word, text = str(error["code"]), str(error["message"])
        except (ValueError, KeyError, TypeError):   # not the service's own words: a proxy's page, say
            self.word, text = "", body[:300]
        self.today = "PerDay" in body
        if self.today:
            text = "the free questions of today are over, they start again at midnight in California"
        super().__init__("refused with code %d: %s" % (code, text.strip(" .\n")))


def say(text):
    print("\r" + text, flush=True)   # over the count of the questions, that learn() keeps on the last line


def fetch(request):
    """(the bytes of the answer, the seconds it took). A line that drops, a busy service and a limit are tried again."""
    for wait in (5, 15, 30, 60, None):
        started = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read(), time.monotonic() - started
        except urllib.error.HTTPError as error:
            why = Refused(error.code, error.read().decode("utf-8", "replace"))
            if error.code == 429 and error.url == URL:
                too_many.append(started)
            if why.today or error.code not in (429, 500, 502, 503, 504):
                raise why from None
        except (OSError, http.client.HTTPException) as error:
            why = Stop("no answer: %s" % error)
        if wait is None:
            raise why
        say("  %s. Again in %d s" % (why, wait))
        time.sleep(wait)


def ask(key, picture):
    """What Decision 2 says of one picture (JPEG bytes)."""
    body = {"model": "gemini-decision-2", "questions": QUESTIONS, "input": [
        {"type": "image", "data": base64.b64encode(picture).decode(), "mime_type": "image/jpeg", "resolution": "high"}]}
    request = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    request.add_unredirected_header("x-goog-api-key", key)
    try:
        said, seconds = fetch(request)
    except Refused as error:
        if error.word in BLOCKED:   # a filter of Google's: no warning comes from this picture
            return {"failing": 0.0, "kind": {error.word: 1.0}, "tokens": 0, "s": 0.0}
        raise
    try:
        answer = json.loads(said)
        return {"failing": float(answer["answers"]["failing"]["noul"]), "kind": answer["answers"].get("kind", {}).get("probabilities"),
                "tokens": int(answer.get("usage", {}).get("total_tokens") or 1400), "s": round(seconds, 2)}
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Stop("an answer this script cannot read: %s" % said[:500].decode("utf-8", "replace")) from None


def public_picture(path, frame):
    """A public picture as KlippEye sends one, at most 1080 wide and JPEG 85; None when this OpenCV cannot read it."""
    import cv2
    import numpy
    cv2.setNumThreads(1)
    data = fetch(HUB + urllib.parse.quote((FILMS if frame else PHOTOS) + path))[0]
    if frame:
        with tempfile.NamedTemporaryFile(suffix=os.path.splitext(path)[1]) as film:
            film.write(data)
            film.flush()
            reader = cv2.VideoCapture(film.name)
            reader.set(cv2.CAP_PROP_POS_FRAMES, int(frame))
            image = reader.read()[1]
            reader.release()
    else:
        image = cv2.imdecode(numpy.frombuffer(data, numpy.uint8), cv2.IMREAD_COLOR)
    if image is None:
        return None
    scale = min(1.0, 1080 / max(image.shape[:2]))
    image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()


def moment(one):
    """When the print failed; never, for one that went well."""
    return one["failed_at"] if one["outcome"] == "failed" else math.inf


def looks_of(one, every):
    """The pictures the monitor would ask about, one every `every` seconds; of a long good part, MOST_LOOKS spread evenly."""
    due, chosen = 0, []
    for i, (_number, t, _path) in enumerate(one["pictures"]):
        if t >= due:
            chosen.append(i)
            due = t + every
    good = [i for i in chosen if one["pictures"][i][1] < moment(one)]
    return good[::max(1, math.ceil(len(good) / MOST_LOOKS))] + chosen[len(good):][:MOST_LOOKS]


def follow(one, every, look):
    """One print as the monitor would follow it: [(time, probability, (time, probability) of the second look or None)].
    look(one, i) is the answer about its picture i, None when it was not asked."""
    rows, pictures = [], one["pictures"]
    for i in looks_of(one, every):
        first, t, again = look(one, i), pictures[i][1], None
        if first is None:
            continue
        if first["failing"] >= SUSPECT:
            j = next((j for j in range(i + 1, len(pictures)) if pictures[j][1] >= t + SECOND_AFTER), None)
            second = None if j is None else look(one, j)
            again = second and (pictures[j][1], second["failing"])
        rows.append((t, first["failing"], again))
    return rows


def odds(p):
    p = min(max(p, 0.001), 0.999)
    return math.log(p / (1 - p))


def warnings_of(rows, cut, second, rise):
    """When a rule would warn: a look at `cut` or more; with `second`, its second look; with `rise`, only when that is well
    above the middle of the looks before (at least three)."""
    times, before = [], []
    for t, p, again in rows:
        when, sure = (again or (t, 0.0)) if second else (t, p)
        if sure >= cut and (not rise or (len(before) >= 3 and odds(sure) - statistics.median(before) >= RISE)):
            times.append(when)
        before.append(odds(p))
    return times


def line_of(one, rows):
    good, bad = [r[1] for r in rows if r[0] < moment(one)], [r[1] for r in rows if r[0] >= moment(one)]
    zero = moment(one) if one["outcome"] == "failed" else one["pictures"][0][1]
    said = ["%d looks while fine, highest %.0f%%" % (len(good), 100 * max(good))] if good else []
    said += ["%d after the failure, middle %.0f%%" % (len(bad), 100 * statistics.median(bad))] if bad else []
    warned = warnings_of(rows, CUTS[0], True, False)
    if warned:
        minutes = ", ".join("%.0f" % ((t - zero) / 60) for t in warned[:5])
        said.append("two looks warn at minute %s%s" % (minutes, " (0 is the failure)" if one["outcome"] == "failed" else ""))
    return "%-6s %s: %s" % (one["outcome"], one["id"], "; ".join(said))


def table(followed):
    """What each rule would have done on [(print, its rows)]."""
    good = sum(one["outcome"] == "ok" for one, _rows in followed)
    failed = sum(any(r[0] >= moment(one) for r in rows) for one, rows in followed)
    looks = sum(r[0] < moment(one) for one, rows in followed for r in rows)
    form = "%-19s %-9s %-15s %-12s %-22s %s"
    lines = [form % ("warns after", "yes from", "failures caught", "after", "good prints disturbed", "wrong warnings")]
    for name, second, rise in RULES:
        for cut in CUTS:
            late, disturbed, wrong = [], 0, 0
            for one, rows in followed:
                times = warnings_of(rows, cut, second, rise)
                late += [t - moment(one) for t in times if t >= moment(one)][:1]
                disturbed += one["outcome"] == "ok" and bool(times)
                wrong += sum(t < moment(one) for t in times)
            lines.append(form % (name, "%.0f%%" % (100 * cut), "%d of %d" % (len(late), failed),
                                 "%.1f min" % (statistics.median(late) / 60) if late else "-",
                                 "%d of %d" % (disturbed, good), "%d in %d looks" % (wrong, looks)))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Tries Gemini Decision 2 on pictures whose answer is known.")
    parser.add_argument("--data", default=access.data_dir_default(), help="KlippEye's data folder")
    parser.add_argument("--every", type=float, default=60, help="seconds between two looks (60)")
    parser.add_argument("--limit", type=int, default=1200, help="questions in this run (1200)")
    args = parser.parse_args()
    os.nice(19)   # a print going on comes first
    try:
        with open(os.path.join(args.data, "ai.json"), encoding="utf-8") as handle:
            key = str((json.load(handle).get("keys") or {}).get("gemini") or "").strip()
    except (OSError, ValueError) as error:
        sys.exit("KlippEye's keys cannot be read: %s" % error)
    if not key or not key.isascii() or not key.isprintable():
        sys.exit("No Gemini key is saved in KlippEye. Settings, AI monitor, «Keys of the AI services»: «Get a key» next to Google Gemini.")

    judged = labelled_prints.same_print_once(labelled_prints.prints_of(args.data))
    prints = sorted((p for p in judged if p["outcome"] == "ok" or p["failed_at"]), key=lambda p: -(p["started"] or 0))
    if len(prints) < len(judged):
        print("%d failed prints are left out: when they failed is not marked." % (len(judged) - len(prints)))
    order = []
    for kind in ("recording", "review"):   # a failed one and a good one in turn, the newest first
        pairs = itertools.zip_longest(*([p for p in prints if (p["kind"], p["outcome"]) == (kind, outcome)] for outcome in ("failed", "ok")))
        order += [p for pair in pairs for p in pair if p]
    answers = {(row["print"], row["n"]): row for row in (labelled_prints._json_lines(OUT) if os.path.isfile(OUT) else []) if row.get("asked") == ASKED}
    public = [(int(line.split()[0]), line.split()[1], "".join(line.split()[2:])) for line in PUBLIC.split("\n") if line]
    looks = sum(1 for p in order for i in looks_of(p, args.every) if (p["id"], p["pictures"][i][0]) not in answers)
    looks += sum((path, 0) not in answers for _label, path, _frame in public)
    print("%d public pictures and %d judged prints: %d questions to ask, at least %d minutes. Ctrl+C stops it; run again, it goes on from there."
          % (len(public), len(order), looks, math.ceil(min(looks, args.limit) * 1400 / TOKENS_A_MINUTE)), flush=True)

    new = []

    def learn(name, number, label, picture):
        if len(new) >= args.limit:
            raise Stop("%d questions asked. Run it again to go on" % args.limit)
        said = ask(key, picture)
        row = dict({"asked": ASKED, "print": name, "n": number, "label": label}, **said)
        with open(OUT, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        new.append(row)
        answers[name, number] = row
        print("\r%d questions" % len(new), end="", flush=True)
        time.sleep(max(0.0, said["tokens"] * 60 / TOKENS_A_MINUTE - said["s"]))

    def saved(one, i):
        return answers.get((one["id"], one["pictures"][i][0]))

    def look(one, i):
        if saved(one, i) is None:
            number, t, path = one["pictures"][i]
            with open(path, "rb") as handle:
                learn(one["id"], number, labelled_prints.label_at(one, t), handle.read())
        return saved(one, i)

    try:
        for label, path, frame in public:
            if (path, 0) in answers:
                continue
            try:
                picture = public_picture(path, frame)
            except (Stop, ImportError) as error:
                say("The public pictures are left out: %s" % error)
                break
            if picture:
                learn(path, 0, label, picture)
        for one in order:
            say(line_of(one, follow(one, args.every, look)))
    except Stop as error:
        say("Stopped: %s." % error)
    except KeyboardInterrupt:
        say("Stopped. Run it again to go on.")

    seen = [[answers[path, 0]["failing"] for label, path, _frame in public if label == wanted and (path, 0) in answers] for wanted in (1, 0)]
    if any(seen):
        print("\npublic pictures, one look each:")
        for cut in CUTS:
            print("yes from %.0f%%: failures seen %d of %d, good ones taken for a failure %d of %d"
                  % (100 * cut, sum(p >= cut for p in seen[0]), len(seen[0]), sum(p >= cut for p in seen[1]), len(seen[1])))
    for kind, name in (("recording", "recordings"), ("review", "answers to «How did the print go?», with their small pictures")):
        followed = [(one, rows) for one, rows in ((one, follow(one, args.every, saved)) for one in order if one["kind"] == kind) if rows]
        if followed:
            seconds = sum(r[2] is not None for _one, rows in followed for r in rows)
            print("\n%s, a look every %.0f s (%d second looks):\n%s" % (name, args.every, seconds, table(followed)))
    if new:
        print("\n%d questions in this run, %.0f tokens each, %.1f s each, the slowest %.1f s. Google said «too many» %d times."
              % (len(new), statistics.mean(r["tokens"] for r in new), statistics.median(r["s"] for r in new), max(r["s"] for r in new), len(too_many)))
    if answers:
        print("All the answers are in %s" % OUT)


if __name__ == "__main__":
    main()
