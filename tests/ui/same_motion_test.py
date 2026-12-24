"""1.202.0: the same kind of thing moves in the same way everywhere. The pill of the tab bar (it stretches from the old choice to the
new one) on segments, chips, swatches, looks, the rows of the settings on a computer and the tiles of the files; every section that
unfolds unfolds with a height; a row taken away flies out, a moved one slides, a new one rises, in the settings' lists too; a button
whose words change runs to its new width; rows and segments give under the finger. At rest nothing moves and nothing is drawn differently.
Usage: same_motion_test.py <html> <outdir> <port>"""
import sys, os
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []


def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:500]) if (extra != "" and not cond) else ""), flush=True)


def fresh(w=390, h=844, tab="home", reduced=False, **state):
    mock.reset()
    if state: mock.set(**state)
    P = Page(b, mock, w, h)
    if reduced: P.pg.emulate_media(reduced_motion="reduce")
    P.goto(tab, 2000)
    return P


def settings_page(P, entry):
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.idle()
    P.pg.locator('.drawer .set-entry[data-page="%s"]' % entry).first.click(); P.idle()


# what a pill does after `to` is clicked: where it starts, how wide it gets on its way, where it ends (all in page pixels)
PILL = """([group, to]) => new Promise(done => {
  const g = document.querySelector(group), all = [...g.querySelectorAll('button')], from = all.find(e => /is-(selected|active|on)/.test(e.className)), el = g.querySelector(to);
  const box = (e) => { const r = e.getBoundingClientRect(), s = getComputedStyle(e, '::before'); const n = (k) => parseFloat(s[k]) || 0; return { l: r.left + e.clientLeft + n('left'), r: r.right - e.clientLeft - n('right'), t: r.top + e.clientTop + n('top'), b: r.bottom - e.clientTop - n('bottom'), o: +s.opacity }; };
  const a = box(from); el.click();
  const seen = []; const t0 = performance.now();
  const tick = () => { seen.push(box(el)); if (performance.now() - t0 < 900) requestAnimationFrame(tick); else { const e = box(el), last = el.getBoundingClientRect(); done({ from: a, first: seen[0], wide: Math.max(...seen.map(s => s.r - s.l)), tall: Math.max(...seen.map(s => s.b - s.t)), end: e, w: last.width, h: last.height, dir: el.getAttribute('data-slide'), old: box(from).o }); } };
  requestAnimationFrame(tick); })"""


def near(a, b, by=14): return abs(a - b) <= by


def pill(P, group, to):
    P.pg.wait_for_selector(group + " " + to); P.idle()
    return P.pg.evaluate(PILL, [group, to])


with sync_playwright() as p:
    b = p.chromium.launch()

    # ------------------------------------------------------------------ the pill of a segment, of chips, of rows
    P = fresh(tab="files")
    r = pill(P, ".files-section-switch", "[data-files-section=timelapse]")
    ok("1.202.0: a segment's pill starts on the old choice and stretches over to the new one, like the tab bar's",
       r["dir"] == "fwd" and near(r["first"]["l"], r["from"]["l"]) and r["wide"] > 1.5 * r["w"], r)
    ok("... it ends on the new one, exactly, and the old one has none left", near(r["end"]["r"] - r["end"]["l"], r["w"], 1) and r["end"]["o"] == 1 and r["old"] == 0, r)
    r = pill(P, ".files-section-switch", "[data-files-section=files]")
    ok("... and back, the other edge ahead", r["dir"] == "back" and r["wide"] > 1.5 * r["w"] and near(r["end"]["r"] - r["end"]["l"], r["w"], 1), r)
    P.close()

    P = fresh(printing=True)
    r = pill(P, ".zoffset-steps", "button:nth-child(4)")
    ok("1.202.0: the same for chips (the steps of the Z-offset)", r["dir"] == "fwd" and near(r["first"]["l"], r["from"]["l"]) and r["wide"] > 1.5 * r["w"] and near(r["end"]["r"] - r["end"]["l"], r["w"], 1), r)
    settings_page(P, "appearance")
    r = pill(P, ".look-choices", "[data-look-choice=material]")
    ok("1.202.0: the same downwards (the list of the looks)", r["dir"] == "down" and near(r["first"]["t"], r["from"]["t"]) and r["tall"] > 1.5 * r["h"], r)
    r = pill(P, ".accent-swatches", "[data-accent=pink]")
    ok("1.202.0: to another row and column it flies in one piece", r["dir"] == "free" and near(r["first"]["l"], r["from"]["l"], 30) and r["wide"] < 1.4 * r["w"], r)
    P.idle()
    P.pg.locator('.macro-colors, .set-chips').first.wait_for()
    ok("no page errors (pills)", not [e for e in P.errors if "pageerror" in e], P.errors[:3])
    P.close()

    P = fresh(w=1440, h=900)
    settings_page(P, "motion")
    P.pg.locator('.drawer__list .set-entry[data-page="camera"]').scroll_into_view_if_needed()
    r = pill(P, ".drawer__list", '[data-page="camera"]')
    ok("1.202.0: on a computer the open page of the settings has the same marker, also from one group to the next", r["dir"] in ("down", "up") and near(r["first"]["t"], r["from"]["t"]) and near(r["end"]["b"] - r["end"]["t"], r["h"], 1), r)
    P.close()

    # several chips ticked at once are not a choice of one: nothing slides
    P = fresh()
    settings_page(P, "macros")
    if P.pg.locator('[data-macro-mode="groups"], .set-choice').count(): P.pg.locator(".set-choice").nth(1).click(); P.idle()
    if P.pg.locator(".macro-group-edit").count() == 0: P.pg.locator(".macro-group-new").first.click(); P.idle()
    state = P.pg.locator('.macro-group-edit [data-state="paused"]').first; state.click(); P.idle()
    ok("1.202.0: a chip that is only ticked or unticked has no pill in flight", state.get_attribute("data-slide") is None)

    # ------------------------------------------------------------------ the rows of a list in the settings: new, moved, taken away
    P.pg.locator(".macro-group-new").first.click()
    ROWS = "() => [...document.querySelectorAll('.drawer__body > .macro-group-edit')].map(e => e.dataset.groupId || '')"
    ok("1.202.0: a new group of macros rises in", P.until("() => document.getAnimations().some(a => a.effect.target && a.effect.target.matches && a.effect.target.matches('.macro-group-edit') && !a.animationName)"))
    P.idle(); before = P.pg.evaluate(ROWS)
    P.pg.locator('.macro-group-edit').last.get_by_role("button", name="Sposta il gruppo su").click()
    moving = P.pg.evaluate("() => document.getAnimations().filter(a => a.effect.target && a.effect.target.matches && a.effect.target.matches('.macro-group-edit')).length")
    ok("1.202.0: a moved group slides to its new place, and so does the one it passes", moving == 2 and P.pg.evaluate(ROWS) == before[:-2] + [before[-1], before[-2]], (moving, before, P.pg.evaluate(ROWS)))
    P.idle()
    P.pg.locator('.macro-group-edit').first.get_by_role("button", name="Elimina il gruppo").click()
    P.pg.locator(".confirm-card .oui-btn--danger").click()
    P.pg.wait_for_selector(".macro-group-edit.is-leaving", state="attached")
    gone = P.pg.evaluate("() => { const e = document.querySelector('.macro-group-edit.is-leaving'); return [e.inert, e.getAttribute('aria-hidden'), e.hasAttribute('data-group-id'), e.querySelectorAll('[id]').length]; }")
    ok("1.202.0: a deleted group flies out after its question, out of reach meanwhile", gone == [True, "true", False, 0], gone)
    ok("... then it is gone and the others are the page's own", P.until("(n) => document.querySelectorAll('.macro-group-edit').length === n && !document.querySelector('.is-leaving')", len(before) - 1))
    # a question drawn inside a list closes like every question: it is not a row
    P.pg.locator('.macro-group-edit').first.get_by_role("button", name="Elimina il gruppo").click(); P.idle()
    P.pg.locator(".confirm-card .oui-btn").first.click()
    ok("1.202.0: a question about a row leaves in its own way, not as a row", P.until("() => !document.querySelector('.confirm-card')", timeout=450) and P.pg.locator(".is-leaving").count() == 0)
    ok("no page errors (lists)", not [e for e in P.errors if "pageerror" in e], P.errors[:3])
    P.close()

    # the queue: Moonraker gives every job a new id when one moves, also one that another file had; the rows slide all the same
    jobs = [{"filename": n, "job_id": "00000000%02d" % i, "time_added": 1.0} for i, n in enumerate(("Benchy_0.2mm_PLA.gcode", "Vase_mode.gcode", "Bracket.gcode"))]
    P = fresh(tab="files", queue_on=True, queue_state="paused", queue=jobs)
    P.pg.evaluate("() => document.querySelectorAll('.queue-row').forEach((e, i) => (e.__was = i))")
    P.pg.locator(".queue-row").first.get_by_role("button", name="Giù").click()
    ok("1.202.0: a job moved down slides, it is not drawn again", P.until("() => { const r = [...document.querySelectorAll('.queue-row')]; return r.length === 3 && r[0].__was === 1 && r[1].__was === 0 && r[1].getAnimations().length === 1; }"),
       P.pg.evaluate("() => [...document.querySelectorAll('.queue-row')].map(e => [e.__was, e.getAnimations().length])"))
    P.close()

    # ------------------------------------------------------------------ sections that unfold, a button whose words change
    P = fresh(w=1440, h=900, printing=True)
    H = "() => document.querySelector('.desk-print').offsetHeight"
    h0 = P.pg.evaluate(H); P.pg.locator("[data-print-more]").click()
    P.until("(h) => document.querySelector('.desk-print').offsetHeight > h", h0); h1 = P.pg.evaluate(H); P.idle(); h2 = P.pg.evaluate(H)
    ok("1.202.0: «More details» unfolds with a height, on the computer too", h0 < h1 < h2, (h0, h1, h2))
    P.pg.locator("[data-print-more]").click(); P.until("() => !document.querySelector('.print-details')"); P.idle()
    ok("... and folded it takes no room", P.pg.evaluate(H) == h0, (P.pg.evaluate(H), h0))
    live = "(on) => document.querySelector('.desk-print .oui-progress').classList.contains('oui-progress--live') === on"
    was = P.until(live, True); mock.set(printing=True, paused=True)
    ok("1.202.0: the light runs along the computer's bar too, while it prints", was and P.until(live, False))
    P.close()
    P = fresh()
    settings_page(P, "notifications"); P.pg.locator("[data-ntfy-on]").click(); P.pg.wait_for_selector("[data-ntfy-test]"); P.idle()
    P.pg.evaluate("""() => { window.__w = []; const animate = Element.prototype.animate; Element.prototype.animate = function (f, t) { if (this.matches('[data-ntfy-test]')) window.__w.push(JSON.stringify(f)); return animate.call(this, f, t); }; }""")
    P.pg.locator("[data-ntfy-test]").click()
    ok("1.202.0: a button whose words change after its tap fades them in and runs to its new width", P.until("() => ['color', 'width'].every(k => window.__w.some(f => f.includes(k)))"), P.pg.evaluate("() => window.__w"))
    P.close()

    # ------------------------------------------------------------------ under the finger
    P = fresh(tab="files")
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.idle()
    for name, at in (("a row of the settings", ".drawer .set-entry"), ("a segment", ".files-section-switch button:last-child")):
        if "drawer" not in at: P.pg.keyboard.press("Escape"); P.until("() => !document.querySelector('.drawer')"); P.idle()
        P.pg.locator(at).first.hover(); P.pg.mouse.down()
        down = P.until("(s) => { const v = parseFloat(getComputedStyle(document.querySelector(s)).scale); return v > 0.9 && v < 1; }", at)
        P.pg.locator(".drawer__head" if "drawer" in at else ".app-header").first.hover(); P.pg.mouse.up()
        ok("1.202.0: %s gives under the finger and springs back" % name, down and P.until("(s) => ['none', '1'].includes(getComputedStyle(document.querySelector(s)).scale)", at), P.pg.evaluate("(s) => getComputedStyle(document.querySelector(s)).scale", at))
    P.close()

    # ------------------------------------------------------------------ reduced motion: at once
    P = fresh(tab="files", reduced=True)
    r = pill(P, ".files-section-switch", "[data-files-section=timelapse]")
    ok("1.202.0: with reduced motion the pill is on the new choice at once", r["wide"] < 1 + max(r["w"], r["from"]["r"] - r["from"]["l"]) and near(r["end"]["r"] - r["end"]["l"], r["w"], 1), r)
    P.close()

print("\n%d failed: %s" % (len(FAILS), FAILS) if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
