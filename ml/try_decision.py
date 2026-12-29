#!/usr/bin/env python3
"""
Tries Google's Gemini Decision 2 as the eye of the AI monitor, on pictures whose answer is known: one look a minute and,
when it suspects a failure, a second look at a new picture. It says how many failures it would have caught, how late,
and how many good prints it would have disturbed, counting its answers in three ways:

  plain      «is the print failing?» alone, for which an empty bed is normal
  height     also «what does it show?», which from 5 mm up says how high the print is and that an empty bed is a failure (KlippEye now)
  + objects  both, with how many objects are printed and where they are in the picture

    python3 ~/klippeye/ml/try_decision.py                  on the Raspberry, with the Gemini key saved in KlippEye's settings
    python3 ~/klippeye/ml/try_decision.py --every 30       two looks a minute
    python3 ~/klippeye/ml/try_decision.py --limit 5000     more questions in one go (the free plan gives 10,000 a day)

The tables: «caught» are the failures it warned of, «after» how long after the moment the person chose, «disturbed» the good
prints with a wrong warning or more, «wrong» all the wrong warnings.

The pictures: 71 public ones of four other printers, from Hugging Face (PUBLIC, about 270 MB to download), then the prints of
this printer that the person judged, the recordings first and then the answers to «How did the print go?». The height comes from
the recordings; the objects also need the camera's calibration, and a recording made with the camera where it is now.
Google receives the pictures and the questions, nothing else. KlippEye's folder is only read, and the printer is never
talked to. Every answer is kept in ~/try_decision.jsonl: stopped with Ctrl+C or by the limit, it goes on from there the
next time, and a question already asked about a picture is not asked again.
Needs OpenCV, which KlippEye installs.
"""
import argparse
import base64
import functools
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

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", name) for name in ("backend", "scripts")]
import access  # noqa: E402
import camera_watch  # noqa: E402
import labelled_prints  # noqa: E402
import print_zone  # noqa: E402
import replay  # noqa: E402
from ai_verdict import VIEW, decision_failing, decision_questions, height_reached  # noqa: E402  (the monitor's own)
from monitor_core import HAS_CV2, cv2, np  # noqa: E402

URL = "https://generativelanguage.googleapis.com/v1beta/decisions"
WAYS = ("plain", "height", "+ objects")
BLOCKED = ("safety", "prohibited_content", "blocklist", "image_safety", "content_blocked")
OUT = os.path.expanduser("~/try_decision.jsonl")
TOKENS_A_MINUTE = 45000   # the free plan gives 50,000
SUSPECT = 0.3             # from here on a second look is asked for
SECOND_AFTER = 20         # seconds from a look to its second one
MOST_LOOKS = 60           # of the good part of a print, spread evenly, and as many after the failure
CUTS = (0.5, 0.7, 0.9)

HUB = "https://huggingface.co/datasets/"
FILMS = "v2thegreat/bambu-timelapse-dataset/resolve/d53baa782e6924d17cd1f689ab7272a479cbe3fc/train/timelapses/"   # CC BY 4.0
PHOTOS = ("DasKunststoffZentrumSKZ/Errors_Additive_Manufacturing_Plattform_Cam/resolve/"
          "ca192db90b68cd5df4f8a0adcd7dbb9c1b8699fa/images/")   # CC BY-SA 4.0
PUBLIC_HEIGHT = 35   # mm, what the question says of the public pictures: their real height is not known
# 1 failed or 0 fine, the file and, for a film, which of its pictures. A film's picture 0 is the empty bed before the print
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
1 Borillion/video_2023-09-17_22-04-11.mp4 0
1 Borillion/video_2023-09-25_19-40-43.mp4 0
1 Borillion/video_2023-11-05_16-12-10.mp4 0
1 Similar-Ad-1223/video_2024-10-27_22-32-02.mp4 0
1 v2thegreat/video_2024-12-07_19-32-47.avi 0
0 Borillion/video_2023-09-28_19-56-06.mp4 481
0 Borillion/video_2023-10-22_11-03-59.mp4 169
0 Similar-Ad-1223/video_2024-08-23_22-55-39.mp4 585
1 Similar-Ad-1223/video_2024-08-23_22-55-39.mp4 0
0 Similar-Ad-1223/video_2024-09-01_20-19-52.mp4 169
1 Similar-Ad-1223/video_2024-09-01_20-19-52.mp4 0
0 Similar-Ad-1223/video_2024-10-03_18-02-24.mp4 182
1 Similar-Ad-1223/video_2024-10-03_18-02-24.mp4 0
0 Similar-Ad-1223/video_2024-10-05_20-27-22.mp4 250
0 Similar-Ad-1223/video_2024-10-13_18-30-07.mp4 186
0 Similar-Ad-1223/video_2024-10-15_03-03-14.mp4 187
0 Similar-Ad-1223/video_2024-10-23_21-20-00.mp4 238
1 Similar-Ad-1223/video_2024-10-23_21-20-00.mp4 0
0 Similar-Ad-1223/video_2024-10-28_04-37-57.mp4 177
0 Similar-Ad-1223/video_2024-10-30_20-18-33.mp4 307
0 Similar-Ad-1223/video_2024-11-25_16-20-36.mp4 163
0 Similar-Ad-1223/video_2024-12-03_06-37-27.mp4 188
1 Similar-Ad-1223/video_2024-12-03_06-37-27.mp4 0
0 Similar-Ad-1223/video_2025-01-07_20-11-35.mp4 162
1 Similar-Ad-1223/video_2025-01-07_20-11-35.mp4 0
0 v2thegreat/video_2024-09-28_07-41-16.avi 160
0 v2thegreat/video_2024-11-19_07-06-57.avi 173
1 v2thegreat/video_2024-11-19_07-06-57.avi 0
0 v2thegreat/video_2024-11-24_14-41-05.avi 174
1 v2thegreat/video_2024-11-24_14-41-05.avi 0
0 v2thegreat/video_2024-12-01_15-18-36.avi 198
1 v2thegreat/video_2024-12-01_15-18-36.avi 0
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


def questions_of(way, now):
    """What is asked about a picture for one of the WAYS, from what KlippEye knew then (known_of); what is not known is not said.
    «plain» and «height» count the same answer (likely)."""
    questions = decision_questions(now.get("height"))
    if way == "+ objects" and now.get("box"):
        x, y, w, h = now["box"]
        said = "%s being printed, between %d%% and %d%% of the width of the picture and between %d%% and %d%% of its height. " % (
            "1 object is" if now["objects"] == 1 else "%d objects are" % now["objects"], 100 * x, 100 * (x + w), 100 * y, 100 * (y + h))
        for question in questions.values():
            question["instructions"] = question["instructions"].replace(VIEW, VIEW + said)
    return questions


def likely(way, said, now):
    """How likely a failure is (0-1) for one of the WAYS, from Decision's answer to its questions."""
    return said["failing"] if way == "plain" else decision_failing(said["failing"], said["kind"] or {}, now.get("height"))


def mark(questions):
    """The name of a question among the kept answers: an answer to other words is another one."""
    return hashlib.sha256(json.dumps(questions).encode()).hexdigest()[:8]


def ask(key, questions, picture):
    """What Decision 2 says of a picture (JPEG bytes)."""
    body = {"model": "gemini-decision-2", "questions": questions, "input": [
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


def jpeg(image):
    """A picture as KlippEye sends one: at most 1080 on the longer side, JPEG 85."""
    scale = min(1.0, 1080 / max(image.shape[:2]))
    image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()


@functools.lru_cache(maxsize=1)   # of some films PUBLIC wants two pictures, one after the other
def download(path):
    return fetch(HUB + urllib.parse.quote(path))[0]


def public_picture(path, frame):
    """A public picture; None when this OpenCV cannot read it."""
    data = download((FILMS if frame else PHOTOS) + path)
    if frame:
        with tempfile.NamedTemporaryFile(suffix=os.path.splitext(path)[1]) as film:
            film.write(data)
            film.flush()
            reader = cv2.VideoCapture(film.name)
            reader.set(cv2.CAP_PROP_POS_FRAMES, int(frame))
            image = reader.read()[1]
            reader.release()
    else:
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return None if image is None else jpeg(image)


def known_of(one, data):
    """What KlippEye knew of a print, as a function of the place of a picture: {"height": the one reached, "objects": how many,
    "box": where they are in the picture}. An answer to «How did the print go?» keeps none of it; the objects need a good
    calibration, and the camera where it was then or moved as little as KlippEye corrects."""
    if one["kind"] != "recording":
        return lambda i: {}
    folder = os.path.dirname(one["pictures"][0][2])
    rows = {row.get("n"): row for row in labelled_prints._json_lines(os.path.join(folder, "frames.jsonl"))}
    nozzle = [(rows[n].get("live") or rows[n].get("pos") or [None] * 3)[2] for n, _t, _path in one["pictures"]]
    objects = ((replay.read_json(os.path.join(folder, "session.json")) or {}).get("zone") or {}).get("objects")
    masks, reference, first = replay.load_masks(data), cv2.imread(os.path.join(data, "camera_reference.jpg")), cv2.imread(one["pictures"][0][2])
    calibration = None
    if objects and masks and masks["limits"] and reference is not None and first is not None:
        size = first.shape[1], first.shape[0]
        moved = camera_watch.compare(cv2, np, cv2.resize(reference, size, interpolation=cv2.INTER_AREA), first)
        if moved["state"] == "ok":
            calibration = dict(masks["calibration"], correction=None)
        elif camera_watch.agree(moved, masks["calibration"].get("shift_fix")):
            calibration = masks["calibration"]

    @functools.lru_cache(maxsize=None)
    def known(i):
        now, z = {"height": height_reached(nozzle[:i + 1])}, nozzle[i]
        box = calibration and z is not None and print_zone.box_of(print_zone.outlines(calibration, objects, z, *masks["limits"])["expected"])
        if box:
            now.update(objects=len(objects), box=box)
        return now
    return known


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
    look(one, i) is the probability of a failure in its picture i."""
    rows, pictures = [], one["pictures"]
    for i in looks_of(one, every):
        first, t, again = look(one, i), pictures[i][1], None
        if first >= SUSPECT:
            j = next((j for j in range(i + 1, len(pictures)) if pictures[j][1] >= t + SECOND_AFTER), None)
            again = None if j is None else (pictures[j][1], look(one, j))
        rows.append((t, first, again))
    return rows


def warnings_of(rows, cut, second):
    """When a rule would warn: a look at `cut` or more or, with `second`, its second look."""
    return [again[0] if second else t for t, p, again in rows if ((again or (t, 0.0))[1] if second else p) >= cut]


def line_of(one, rows):
    """One print, a number for each way: the highest probability while it was fine, the middle one after the failure."""
    said = []
    for name, pick, looks in (("highest while fine", max, lambda t: t < moment(one)), ("middle after the failure", statistics.median, lambda t: t >= moment(one))):
        cells = [[p for t, p, _again in each if looks(t)] for each in rows.values()]
        if any(cells):
            said.append(name + " " + " ".join("%.0f%%" % (100 * pick(cell)) if cell else "-" for cell in cells))
    return "%-6s %s: %s" % (one["outcome"], one["id"], ", ".join(said))


def table(followed):
    """What each way would have done on [(print, {way: its rows})]: failures caught, good prints disturbed."""
    form = "%-10s %4s  %-8s %-9s %-10s %-6s %-8s %s"
    lines = ["%17s%-37s%s" % ("", "one look", "a second look too"), form % ("counting", "from", "caught", "after", "disturbed", "wrong", "caught", "disturbed")]
    good = sum(one["outcome"] == "ok" for one, _rows in followed)
    for way in followed[0][1]:
        failed = sum(any(r[0] >= moment(one) for r in rows[way]) for one, rows in followed)
        for cut in CUTS:
            cells = []
            for second in (False, True):
                late, disturbed, wrong = [], 0, 0
                for one, rows in followed:
                    times = warnings_of(rows[way], cut, second)
                    late += [t - moment(one) for t in times if t >= moment(one)][:1]
                    disturbed += one["outcome"] == "ok" and bool(times)
                    wrong += sum(t < moment(one) for t in times)
                cells += ["%d of %d" % (len(late), failed), "%.1f min" % (statistics.median(late) / 60) if late else "-", "%d of %d" % (disturbed, good), wrong]
            lines.append((form % (way, "%.0f%%" % (100 * cut), *cells[:5], cells[6])).rstrip())
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Tries Gemini Decision 2 on pictures whose answer is known.")
    parser.add_argument("--data", default=access.data_dir_default(), help="KlippEye's data folder")
    parser.add_argument("--every", type=float, default=60, help="seconds between two looks (60)")
    parser.add_argument("--limit", type=int, default=1200, help="questions in this run (1200)")
    args = parser.parse_args()
    if not HAS_CV2:
        sys.exit("OpenCV is missing: bash ~/klippeye/scripts/install.sh installs it.")
    os.nice(19)   # a print going on comes first
    cv2.setNumThreads(1)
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
    answers = {(row.get("asked"), row["print"], row["n"]): row for row in (labelled_prints._json_lines(OUT) if os.path.isfile(OUT) else [])}
    public = [(int(line.split()[0]), line.split()[1], "".join(line.split()[2:])) for line in PUBLIC.split("\n") if line]
    public_now = {"height": PUBLIC_HEIGHT}

    def name_of(path, frame):
        return path + " (empty)" * (frame == "0")

    print("Reading %d judged prints, a minute or two..." % len(order), flush=True)
    known = {one["id"]: known_of(one, args.data) for one in order}
    ways = {}   # by print: a recording also gives the height and, with a calibration, where the objects are
    missing = {(mark(questions_of("height", public_now)), name_of(path, frame), 0) for _label, path, frame in public}
    for one in order:
        looks = [(one["pictures"][i][0], known[one["id"]](i)) for i in looks_of(one, args.every)]
        ways[one["id"]] = WAYS if any("box" in now for _number, now in looks) else WAYS[:2] if one["kind"] == "recording" else WAYS[:1]
        missing.update((mark(questions_of(way, now)), one["id"], number) for number, now in looks for way in ways[one["id"]])
    to_ask = min(len(missing - answers.keys()), args.limit)
    print("%d public pictures and %d judged prints: %d questions to ask, at least %d minutes. Ctrl+C stops it; run again, it goes on from there."
          % (len(public), len(order), to_ask, math.ceil(to_ask * 1450 / TOKENS_A_MINUTE)), flush=True)

    new = []

    def learn(name, number, label, way, now, picture):
        """How likely a failure is in a picture; Decision is asked only the first time."""
        questions = questions_of(way, now)
        found = mark(questions), name, number
        if found not in answers:
            if len(new) >= args.limit:
                raise Stop("%d questions asked. Run it again to go on" % args.limit)
            said = ask(key, questions, picture)
            answers[found] = row = dict({"asked": found[0], "height": now.get("height"), "print": name, "n": number, "label": label}, **said)
            with open(OUT, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(row) + "\n")
            new.append(row)
            print("\r%d questions" % len(new), end="", flush=True)
            time.sleep(max(0.0, said["tokens"] * 60 / TOKENS_A_MINUTE - said["s"]))
        return likely(way, answers[found], now)

    def look(way):
        def one_look(one, i):
            number, t, path = one["pictures"][i]
            with open(path, "rb") as handle:
                return learn(one["id"], number, labelled_prints.label_at(one, t), way, known[one["id"]](i), handle.read())
        return one_look

    followed, seen = [], []
    try:
        for label, path, frame in public:
            name, picture = name_of(path, frame), None
            if (mark(questions_of("height", public_now)), name, 0) not in answers:
                try:
                    picture = public_picture(path, frame)
                except Stop as error:
                    say("The public pictures are left out: %s" % error)
                    break
                if not picture:
                    continue
            seen.append((name, label, frame, {way: learn(name, 0, label, way, public_now, picture) for way in WAYS[:2]}))
        if order:
            say("The prints, a number for each way of counting (%s):" % ", ".join(WAYS))
        for one in order:
            followed.append((one, {way: follow(one, args.every, look(way)) for way in ways[one["id"]]}))
            say(line_of(*followed[-1]))
    except Stop as error:
        say("Stopped: %s." % error)
    except KeyboardInterrupt:
        say("Stopped. Run it again to go on.")

    if seen:
        failed, fine, empty = ([told for _name, label, frame, told in seen if kind == (2 if frame == "0" else label)] for kind in (1, 0, 2))
        form = "%-10s %4s  %-14s %-22s %s"
        print("\nthe public pictures, said to be of a print %d mm high:\n%s" % (PUBLIC_HEIGHT, form % ("counting", "from", "failures seen", "good ones disturbed", "empty beds seen")))
        for way in WAYS[:2]:
            for cut in CUTS:
                print(form % ((way, "%.0f%%" % (100 * cut)) + tuple("%d of %d" % (sum(told[way] >= cut for told in group), len(group)) for group in (failed, fine, empty))))
        wrong = [name for name, label, _frame, told in seen if (told["height"] >= CUTS[-1]) != bool(label)]
        print("«height» from %.0f%% is wrong about: %s" % (100 * CUTS[-1], ", ".join(wrong) or "none"))
    for title, chosen in (("the recordings", [(one, {way: rows[way] for way in WAYS[:2]}) for one, rows in followed if one["kind"] == "recording"]),
                          ("the recordings with the objects known and the camera where it is now", [(one, rows) for one, rows in followed if len(rows) == len(WAYS)]),
                          ("the answers to «How did the print go?», with their small pictures", [(one, rows) for one, rows in followed if one["kind"] == "review"])):
        if chosen:
            print("\n%s, %d prints, a look every %.0f s:\n%s" % (title, len(chosen), args.every, table(chosen)))
    if new:
        print("\n%d questions in this run, %.0f tokens each, %.1f s each, the slowest %.1f s. Google said «too many» %d times."
              % (len(new), statistics.mean(r["tokens"] for r in new), statistics.median(r["s"] for r in new), max(r["s"] for r in new), len(too_many)))
    if answers:
        print("\nAll the answers are in %s" % OUT)


if __name__ == "__main__":
    main()
