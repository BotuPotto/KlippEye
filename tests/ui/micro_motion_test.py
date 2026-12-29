"""Release 1.161.0 (the owner's rule R4, small motions): a button that changes state (Copy, Copied) morphs its width and
icon; a text field's label sits inside the empty field and floats up when it has focus or a value; the guided set-up's steps
are joined by a line that fills and wakes the next dot; a removed queue row flies out and the next one moves up; the photo
viewer's picture follows a drag and springs home. Reduced motion makes them instant, and nothing moves at rest.
Usage: micro_motion_test.py <html> <outdir> <port>"""
import sys, os, time
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []
CUR = [None]


def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:500]) if (extra != "" and not cond) else ""), flush=True)


def settled(P, timeout=6.0):
    """Waits for every finite animation and transition to end (the progress sweep and the badge loop never do)."""
    end = time.time() + timeout
    while time.time() < end:
        n = P.pg.evaluate("() => document.getAnimations().filter(a => { const t = a.effect && a.effect.getComputedTiming(); return t && t.iterations !== Infinity && a.playState === 'running'; }).length")
        if n == 0: return True
        P.pg.wait_for_timeout(60)
    return False


def fresh(b, tab="home", w=390, h=844, reduced=False, wait=1800, **state):
    mock.reset()
    if state: mock.set(**state)
    P = Page(b, mock, w, h)
    CUR[0] = P
    if reduced: P.pg.emulate_media(reduced_motion="reduce")
    P.ctx.grant_permissions(["clipboard-read", "clipboard-write"])
    P.goto(tab, wait)
    return P


def settings_page(P, entry, sub=None):
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.locator('.set-entry[data-page="%s"]' % entry).click(); P.settle(900)
    if sub: P.pg.locator('[data-page="%s"]' % sub).click(); P.settle(700)


def errs(P): return [e for e in P.errors if "pageerror" in e or "console.error" in e]


def run(b, reduced):
    tag = "reduced motion: " if reduced else ""

    # ------------------------------------------------------------------ a button that changes state
    P = fresh(b, reduced=reduced)
    settings_page(P, "notifications")
    P.pg.locator("[data-ntfy-on]").click(); P.settle(900)
    P.pg.locator("[data-ntfy-pair] > summary").click(); P.settle(500)
    btn = P.pg.locator("[data-ntfy-pair] .oui-morph")
    ok(tag + "the Copy button is a morphing button with an icon", btn.count() == 1 and btn.locator("svg").count() == 1)
    w0 = btn.bounding_box()["width"]
    ok(tag + "at rest nothing moves on it", btn.evaluate("e => e.getAnimations().length") == 0 and btn.get_attribute("data-morphed") is None)
    # 1.192.0: the width animation is noted as it starts: with reduced motion it lasts 1 ms and may be over before a look
    P.pg.evaluate("""() => { window.__widthAnims = []; const animate = Element.prototype.animate;
      Element.prototype.animate = function (frames, timing) { const a = animate.call(this, frames, timing);
        if (this.classList.contains('oui-morph') && JSON.stringify(frames).includes('width')) window.__widthAnims.push(a.effect.getTiming().duration);
        return a; }; }""")
    btn.click()
    P.pg.wait_for_timeout(30)
    t = P.pg.evaluate("() => window.__widthAnims[0] ?? null")
    ok(tag + "Copy → Copied: the width is animated (not swapped)", t is not None and (t <= 5 if reduced else t >= 300), t)
    if not reduced:
        P.pg.screenshot(path=out + "/copy_mid.png", animations="allow", clip=btn.bounding_box() and {"x": 0, "y": btn.bounding_box()["y"] - 20, "width": 390, "height": 70})
    ok(tag + "... the icon pops in and the label changes", btn.get_attribute("data-morphed") == "1" and "Copi" in btn.inner_text() and btn.locator("svg").count() == 1)
    ok(tag + "... it ends at the new width, and everything stops", settled(P) and abs(btn.bounding_box()["width"] - w0) > 1 and btn.evaluate("e => e.getAnimations().length") == 0, (w0, btn.bounding_box()))
    if not reduced: P.pg.screenshot(path=out + "/copy_after.png", clip={"x": 0, "y": btn.bounding_box()["y"] - 20, "width": 390, "height": 70})
    ok(tag + "no page errors", not errs(P), errs(P)[:2])
    P.close()

    # ------------------------------------------------------------------ the label floats
    P = fresh(b, reduced=reduced)
    settings_page(P, "camera", "camera-main")
    idx = P.pg.evaluate("() => [...document.querySelectorAll('.set-field--float')].findIndex(e => !e.classList.contains('is-floated'))")
    field = P.pg.locator(".set-field--float").nth(idx)
    label = field.locator(".set-field__label")
    inp = field.locator("input")
    ok(tag + "an empty field: its label sits inside it, big, and is a real <label> around the input", field.evaluate("e => e.tagName") == "LABEL" and inp.evaluate("e => e.labels.length") == 1
       and label.bounding_box()["y"] > inp.bounding_box()["y"] and label.bounding_box()["y"] + label.bounding_box()["height"] < inp.bounding_box()["y"] + inp.bounding_box()["height"], (label.bounding_box(), inp.bounding_box()))
    ok(tag + "... the input text stays 16 px, and the label does not move at rest", inp.evaluate("e => getComputedStyle(e).fontSize") == "16px" and label.evaluate("e => e.getAnimations().length") == 0)
    big = label.bounding_box()
    if not reduced: P.pg.screenshot(path=out + "/label_rest.png", clip={"x": 0, "y": inp.bounding_box()["y"] - 10, "width": 390, "height": 80})
    inp.focus()
    P.pg.wait_for_timeout(40)
    ok(tag + "focus: the field is marked as floated and the label's transform is in transition", "is-floated" in field.get_attribute("class") and (reduced or label.evaluate("e => e.getAnimations().some(a => a.transitionProperty === 'transform')")))
    tr = label.evaluate("e => getComputedStyle(e).transitionDuration")
    ok(tag + "... its transition has the spring's length", (tr.split(",")[0].strip() in ("0.001s",)) if reduced else (float(tr.split(",")[0].strip()[:-1]) >= 0.3), tr)
    if not reduced: P.pg.screenshot(path=out + "/label_mid.png", animations="allow", clip={"x": 0, "y": inp.bounding_box()["y"] - 10, "width": 390, "height": 80})
    ok(tag + "... it ends small, at the top of the field, above the text", settled(P) and label.evaluate("e => getComputedStyle(e).transform").startswith("matrix(0.8") and label.bounding_box()["height"] < big["height"] and label.bounding_box()["y"] < big["y"] - 5, (label.evaluate("e => getComputedStyle(e).transform"), big, label.bounding_box()))
    if not reduced: P.pg.screenshot(path=out + "/label_focus.png", clip={"x": 0, "y": inp.bounding_box()["y"] - 10, "width": 390, "height": 80})
    P.pg.evaluate("() => document.activeElement.blur()"); settled(P)
    ok(tag + "left empty: the label comes back into the field", "is-floated" not in field.get_attribute("class") and label.evaluate("e => getComputedStyle(e).transform") == "none")
    ok(tag + "no page errors", not errs(P), errs(P)[:2])
    P.close()

    # ------------------------------------------------------------------ the steps of the guided set-up
    mock.reset()
    P = Page(b, mock, 390, 844, offer_setup=True)
    CUR[0] = P
    if reduced: P.pg.emulate_media(reduced_motion="reduce")
    P.pg.goto(mock.base + "/"); P.pg.wait_for_timeout(2500); settled(P)
    ok(tag + "the steps are dots joined by lines, the first one current and no line filled", P.pg.locator(".setup__dot").count() == P.pg.locator(".setup__line").count() + 1 >= 5 and P.pg.locator(".setup__line.is-filled").count() == 0 and P.pg.locator(".setup__dot.is-current").count() == 1)
    ok(tag + "at rest nothing moves in the set-up", P.pg.evaluate("() => document.querySelector('.setup__dots').getAnimations({subtree: true}).length") == 0)
    P.pg.screenshot(path=out + "/setup_before.png", clip={"x": 0, "y": 0, "width": 390, "height": 140})
    P.pg.locator("[data-setup-next]").click()
    P.pg.wait_for_timeout(60)
    if reduced:
        ok(tag + "Next: the line fills in 1 ms", P.pg.evaluate("() => getComputedStyle(document.querySelector('.setup__line-fill')).transitionDuration") == "0.001s")
    else:
        ok("Next: the line to the next step fills over about 400 ms (a transition on its transform)", P.pg.evaluate("() => { const e = document.querySelector('.setup__line-fill'); const a = e.getAnimations().find(a => a.transitionProperty === 'transform'); return a ? a.effect.getComputedTiming().duration : null; }") == 450)
    if not reduced:
        part = P.pg.evaluate("() => getComputedStyle(document.querySelector('.setup__line-fill')).transform")
        P.pg.screenshot(path=out + "/setup_mid.png", animations="allow", clip={"x": 0, "y": 0, "width": 390, "height": 140})
        ok("... it is part way across at 60 ms", part != "matrix(1, 0, 0, 1, 0, 0)", part)
    ok(tag + "... then the line is full and the next dot has woken (larger, accent)", settled(P) and P.pg.evaluate("() => getComputedStyle(document.querySelector('.setup__line-fill')).transform") == "matrix(1, 0, 0, 1, 0, 0)"
       and P.pg.evaluate("() => getComputedStyle(document.querySelectorAll('.setup__dot')[1]).transform").startswith("matrix(1.5"))
    if not reduced: P.pg.screenshot(path=out + "/setup_after.png", clip={"x": 0, "y": 0, "width": 390, "height": 140})
    P.pg.locator("[data-setup-back]").click(); settled(P)
    ok(tag + "Back: the line empties again", P.pg.locator(".setup__line.is-filled").count() == 0)
    P.close()

    # ------------------------------------------------------------------ a removed row
    jobs = [{"filename": "Benchy_0.2mm_PLA.gcode", "job_id": "00000000%02d" % i, "time_added": 1.0} for i in range(1, 4)]
    P = fresh(b, "files", reduced=reduced, wait=2200, queue_on=True, queue_state="paused", queue=jobs)
    rows = P.pg.locator(".queue-row")
    ys = [r.bounding_box()["y"] for r in rows.all()]
    ok(tag + "three jobs queued, none of them moving", len(ys) == 3 and rows.first.evaluate("e => e.getAnimations().length") == 0 and not rows.first.evaluate("e => e.classList.contains('is-leaving')"))
    P.pg.locator(".queue-row").nth(1).get_by_role("button", name="Rimuovi dalla coda").click()
    if not reduced:
        # 1.207.2: the row flies once the printer has answered, so its flight is stopped half way and read there, not at a fixed time after the click
        mid = P.pg.wait_for_function("""() => {
            const row = document.querySelector('.queue-row.is-leaving'), flight = row && row.getAnimations()[0];
            if (!flight) return null;
            flight.pause();
            flight.currentTime = flight.effect.getTiming().duration / 2;
            const style = getComputedStyle(row), next = [...document.querySelectorAll('.queue-row')].pop();
            return { opacity: +style.opacity, right: new DOMMatrix(style.transform).e, events: style.pointerEvents, height: row.getBoundingClientRect().height, next: next.getBoundingClientRect().y };
        }""", timeout=4000).json_value()
        ok("Remove: the row is still there, flying out (fading, moving right) and not clickable", mid["opacity"] < 0.95 and mid["right"] > 0 and mid["events"] == "none", mid)
        ok("... the gap closes: the next row is already moving up", mid["height"] < 88 and ys[2] - 120 < mid["next"] < ys[2], (mid, ys))
        P.pg.screenshot(path=out + "/row_mid.png", animations="allow", clip={"x": 0, "y": ys[0] - 20, "width": 390, "height": 330})
    ok(tag + "... then the row is gone and the third sits where the second was", P.pg.wait_for_function("document.querySelectorAll('.queue-row').length === 2", timeout=4000) is not None and settled(P) and abs(rows.nth(1).bounding_box()["y"] - ys[1]) < 2, [r.bounding_box()["y"] for r in rows.all()])
    if not reduced: P.pg.screenshot(path=out + "/row_after.png", clip={"x": 0, "y": ys[0] - 20, "width": 390, "height": 330})
    ok(tag + "no page errors", not errs(P), errs(P)[:2])
    P.close()

    # ------------------------------------------------------------------ the photo viewer
    P = fresh(b, reduced=reduced, wait=2500, printing=True, detector_status="scanning", has_analysis=True, analysis_action="PAUSE")
    P.pg.wait_for_selector("[data-ai-question] [data-zoom]"); P.pg.locator("[data-ai-question] [data-zoom]").click()
    P.pg.wait_for_selector(".photo-viewer"); P.pg.wait_for_timeout(300); settled(P)
    img = P.pg.locator(".photo-viewer__stage img")
    turned = P.pg.locator('.photo-viewer[data-rotated="true"]').count() == 1  # a wide picture on an upright phone is turned 90 degrees
    ok(tag + "the picture opens and nothing moves at rest", P.pg.locator(".photo-viewer").count() == 1 and img.evaluate("e => e.getAnimations().length") == 0)
    c = P.pg.locator(".photo-viewer__stage").bounding_box(); x0, y0 = c["x"] + 200, c["y"] + 400
    P.pg.mouse.move(x0, y0); P.pg.mouse.down(); P.pg.mouse.move(x0 + 20, y0 + 40, steps=3); P.pg.mouse.move(x0 + 30, y0 + 80, steps=3)
    tr = img.evaluate("e => getComputedStyle(e).transform")
    ok(tag + "dragging: the picture follows the finger one to one", tr == ("matrix(1, 0, 0, 1, 80, -30)" if turned else "matrix(1, 0, 0, 1, 30, 80)"), (tr, turned))
    if not reduced: P.pg.screenshot(path=out + "/photo_drag.png", animations="allow")
    P.pg.mouse.up()
    P.pg.wait_for_timeout(30)
    ok(tag + "let go: it springs home (an animation runs back to the start; at once with reduced motion)", reduced or img.evaluate("e => e.getAnimations().length") == 1, img.evaluate("e => e.getAnimations().length"))
    ok(tag + "... and rests at its place with the buttons as they were", settled(P) and img.evaluate("e => getComputedStyle(e).transform") == "none" and P.pg.locator(".photo-viewer.is-controls").count() == 1)
    P.pg.mouse.click(x0, y0); P.pg.wait_for_timeout(100)
    ok(tag + "a tap still hides the buttons (a drag does not count as a tap)", P.pg.locator(".photo-viewer.is-controls").count() == 0)
    ok(tag + "no page errors", not errs(P), errs(P)[:2])
    P.close()


with sync_playwright() as p:
    b = p.chromium.launch()
    run(b, False)
    run(b, True)

    # ------------------------------------------------------------------ nothing moves at rest, on the pages with these parts
    for tab, state in (("home", {}), ("files", {"queue_on": True, "queue_state": "paused", "queue": [{"filename": "Benchy_0.2mm_PLA.gcode", "job_id": "0000000001", "time_added": 1.0}]})):
        P = fresh(b, tab, wait=2500, **state)
        settled(P)
        n = P.pg.evaluate("""() => new Promise(done => { let n = 0; const seen = new Set(); const t0 = performance.now();
          const tick = () => { for (const a of document.getAnimations()) { const t = a.effect && a.effect.getComputedTiming(); if (t && t.iterations !== Infinity && !seen.has(a)) { seen.add(a); n++; } } if (performance.now() - t0 < 5000) requestAnimationFrame(tick); else done(n); }; tick(); })""")
        ok(f"at rest [{tab}]: no animation starts during 5 s of polling", n == 0, n)
        P.close()

print("\n%d failed: %s" % (len(FAILS), FAILS) if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
