"""Release 1.108: dark, light or as the device (Settings → Appearance → Theme). Dark at first; Light: the page, the cards,
the top bar and the side menu are light and the text dark (enough contrast), the accent deeper, the browser bar's
colour too; «As the device» follows the device's setting, also when it changes; kept on this device; the code
editor's well stays dark. Against the mock.
Usage: theme_mode_test.py <html> <outdir> <port>"""
import io
import os
import sys
from PIL import Image
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit
atexit.register(mock.stop)
FAILS = []


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


LUM = """(sel) => { const el = document.querySelector(sel); if (!el) return null;
  const rgb = (c) => (c.match(/[\\d.]+/g) || []).slice(0, 3).map(Number);
  const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  return lum(rgb(getComputedStyle(el).color)); }"""
# 1.201.16: what the painted page really shows under a probe: the third grey and the status colours, on the page's own
# background where it is worst and on a card there. The probe is a card with the app's own classes and nothing else around it.
PAINT_SPOT = """([light]) => { document.getElementById('root').style.visibility = 'hidden';
  for (const a of document.getAnimations()) a.cancel(); }"""
PROBE = """([x, y]) => { const d = document.createElement('div'); d.id = 'probe'; d.className = 'oui-card';
  d.style.cssText = 'position:fixed;left:' + x + 'px;top:' + y + 'px;width:260px;padding:8px;display:flex;flex-direction:column;align-items:flex-start;gap:8px';
  const add = (name, cls, style) => { const e = document.createElement('span'); e.className = cls; e.dataset.p = name; e.textContent = 'i i';
    e.style.cssText = 'display:block;padding:4px 40px 4px 8px;' + (style || ''); d.appendChild(e); };
  add('card', '', 'color:var(--oui-text-3)');
  add('row', '', 'color:var(--oui-text-3);background:var(--oui-surface-2)');
  add('badge', 'oui-badge');
  for (const tone of ['ok', 'warn', 'danger']) add(tone, 'oui-badge oui-badge--' + tone);
  add('danger button', 'oui-btn oui-btn--danger-soft');
  // the alarm's question: a soft red button on a soft amber box
  const box = document.createElement('div'); box.className = 'oui-tile oui-tile--warn'; box.style.padding = '8px'; d.appendChild(box);
  const b = document.createElement('span'); b.className = 'oui-btn oui-btn--danger-soft'; b.dataset.p = 'danger on amber'; b.textContent = 'i i'; b.style.cssText = 'padding:4px 40px 4px 8px'; box.appendChild(b);
  // 1.201.17: the line under the chosen row of the settings menu
  const on = document.createElement('div'); on.className = 'set-entry is-active'; on.style.cssText = 'min-height:0;padding:0'; d.appendChild(on);
  const m = document.createElement('span'); m.className = 'oui-row__meta set-entry__meta'; m.dataset.p = 'line of a chosen row'; m.textContent = 'i i'; m.style.cssText = 'padding:4px 40px 4px 8px'; on.appendChild(m);
  document.body.appendChild(d); }"""
BOXES = """() => [...document.querySelectorAll('#probe [data-p]')].map(e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
  const c = document.createElement('canvas').getContext('2d'); c.fillStyle = s.color; c.fillRect(0, 0, 1, 1); return { name: e.dataset.p, x: Math.round(r.right - 14), y: Math.round(r.top + r.height / 2), fg: [...c.getImageData(0, 0, 1, 1).data] }; })"""
BARS = """() => [['warn', 'color-mix(in srgb, var(--oui-warn) 84%, var(--oui-black)), var(--oui-warn)'], ['danger', 'var(--oui-danger-strong), var(--oui-danger)']].map(([tone, colours]) => {
  const bar = document.createElement('div'); bar.className = 'oui-progress__bar oui-progress__bar--' + tone; const want = document.createElement('i'); want.style.backgroundImage = 'linear-gradient(90deg, ' + colours + ')';
  document.body.append(bar, want); return [tone, getComputedStyle(bar).backgroundImage === getComputedStyle(want).backgroundImage]; })"""
# the three greys as they are computed, as [r, g, b]
GREYS = """() => ['--oui-text', '--oui-text-2', '--oui-text-3'].map((v) => { const e = document.createElement('i'); e.style.color = 'var(' + v + ')'; document.body.appendChild(e);
  const c = document.createElement('canvas').getContext('2d'); c.fillStyle = getComputedStyle(e).color; c.fillRect(0, 0, 1, 1); e.remove(); return Array.from(c.getImageData(0, 0, 1, 1).data).slice(0, 3); })"""
LOOK_IDS = "oneui glass material hyperos studio soft fluent aurora night block visor phosphor paper dusk layer blueprint circuit alloy steady darkroom".split()


def luminance(rgb):
    f = [(v / 255 / 12.92) if v / 255 <= 0.03928 else (((v / 255) + 0.055) / 1.055) ** 2.4 for v in rgb[:3]]
    return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]


def contrast(a, b):
    a, b = sorted((luminance(a), luminance(b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def pixels(P):
    return Image.open(io.BytesIO(P.pg.screenshot(animations="disabled"))).convert("RGB")


def painted(P, light):
    """{what: contrast} of the probe's texts over the pixels really painted."""
    P.pg.evaluate(PAINT_SPOT, [light])
    img = pixels(P)
    spots = sorted((luminance(img.getpixel((x, y))), x, y) for x in range(4, 390, 6) for y in range(4, 844, 6))
    # the hardest 1 % is left out: a grid line or a scan line one pixel wide is not the background of a word
    worst, x, y = spots[len(spots) // 100] if light else spots[-len(spots) // 100]
    page = img.getpixel((x, y))
    P.pg.evaluate(PROBE, [max(0, min(x - 100, 130)), max(0, min(y - 100, 440))])
    P.pg.wait_for_timeout(60)
    img, out = pixels(P), {}
    boxes = P.pg.evaluate(BOXES)
    for box in boxes:
        out[box["name"]] = contrast(box["fg"], img.getpixel((box["x"], box["y"])))
    out["page"] = contrast([b for b in boxes if b["name"] == "card"][0]["fg"], page)
    return out


SOFT_RED = """() => { const c = document.createElement('canvas').getContext('2d'); c.fillStyle = getComputedStyle(document.querySelector('[data-p="danger button"]')).backgroundColor;
  c.fillRect(0, 0, 1, 1); return Array.from(c.getImageData(0, 0, 1, 1).data).slice(0, 3); }"""


BG = """() => getComputedStyle(document.documentElement).getPropertyValue('--oui-bg').trim()"""


def open_appearance(P):
    P.pg.locator(".header-btn--menu").click()
    P.pg.wait_for_selector(".drawer")
    P.settle(450)
    P.pg.click('.set-entry[data-page="appearance"]')
    P.settle(900)


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    P = Page(b, mock)
    P.goto("home", 1400)
    ok("dark at first", P.pg.evaluate("() => document.documentElement.getAttribute('data-mode')") is None and P.pg.evaluate(BG) == "#040507")
    open_appearance(P)
    choices = P.pg.locator("[data-mode-choice]")
    ok("Appearance: the three choices, «Dark» chosen", choices.count() == 3 and P.pg.locator('[data-mode-choice="dark"]').get_attribute("aria-checked") == "true"
       and "Come il dispositivo" in P.pg.locator(".mode-choice").inner_text(), P.pg.locator(".mode-choice").inner_text() if choices.count() else "")
    P.pg.click('[data-mode-choice="light"]')
    P.settle(600)
    ok("Light: the page is light", P.pg.evaluate("() => document.documentElement.getAttribute('data-mode')") == "light" and P.pg.evaluate(BG) == "#eef0f5")
    ok("... the browser bar's colour too", P.pg.evaluate("() => document.querySelector('meta[name=theme-color]').getAttribute('content')") == "#eef0f5")
    ok("... the side menu is light, its texts dark", (P.pg.evaluate(LUM, ".drawer__title") or 1) < 0.05, P.pg.evaluate(LUM, ".drawer__title"))
    accent = P.pg.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--oui-accent').trim()")
    ok("... the accent is deeper (white text on it)", accent.lower() != "#b79cff" and P.pg.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--oui-on-accent').trim()") == "#ffffff", accent)
    P.shot_vp(os.path.join(out, "theme_light_appearance.png"))
    P.goto("home", 1400)
    ok("kept on this device (after a reload)", P.pg.evaluate("() => document.documentElement.getAttribute('data-mode')") == "light")
    ok("... cards' titles dark on the light page", (P.pg.evaluate(LUM, ".oui-card-title") or 1) < 0.05, P.pg.evaluate(LUM, ".oui-card-title"))
    P.shot(os.path.join(out, "theme_light_home.png"))

    open_appearance(P)
    P.pg.emulate_media(color_scheme="dark")
    P.pg.click('[data-mode-choice="auto"]')
    P.settle(500)
    ok("«As the device», the device dark: dark", P.pg.evaluate("() => document.documentElement.getAttribute('data-mode')") is None)
    P.pg.emulate_media(color_scheme="light")
    P.settle(500)
    ok("... the device switches to light: the page follows by itself", P.pg.evaluate("() => document.documentElement.getAttribute('data-mode')") == "light")
    P.pg.emulate_media(color_scheme="dark")
    P.settle(500)
    ok("... and back to dark", P.pg.evaluate("() => document.documentElement.getAttribute('data-mode')") is None)
    P.pg.emulate_media(color_scheme="light")
    P.pg.click('[data-mode-choice="dark"]')
    P.settle(500)
    ok("«Dark» again: dark even with the device light", P.pg.evaluate("() => document.documentElement.getAttribute('data-mode')") is None)
    P.close()

    for look in ("glass", "material", "hyperos"):
        mock.reset()
        P = Page(b, mock)
        P.goto("home", 800)
        P.pg.evaluate("(look) => localStorage.setItem('ke_layout', JSON.stringify({ mode: 'light', look }))", look)
        P.goto("home", 1400)
        ok("light with the look %s: a light page, dark titles" % look, P.pg.evaluate("() => document.documentElement.getAttribute('data-look')") == look
           and (P.pg.evaluate(LUM, ".oui-card-title") or 1) < 0.05 and P.pg.evaluate("() => { const c = getComputedStyle(document.documentElement).getPropertyValue('--oui-bg').trim(); return c.startsWith('#f') || c.startsWith('#e') || c.startsWith('color-mix'); }"),
           P.pg.evaluate(BG))
        P.close()
    # 1.201.16: mode and look are on <html> before the page is painted: seen at the moment <body> appears, long before the page's script
    seen = """new MutationObserver((m, o) => { if (document.body) { o.disconnect(); window.__first = [document.documentElement.getAttribute('data-mode'), document.documentElement.getAttribute('data-look'),
      !!document.querySelector('.boot-wait')]; } }).observe(document, { childList: true, subtree: true });"""
    for name, saved, device, want in (("«Light» chosen", '{"mode":"light","look":"paper"}', "dark", ["light", "paper"]), ("«As the device», the device light", '{"mode":"auto"}', "light", ["light", None]), ("a broken choice", "{oops", "light", [None, None])):
        mock.reset()
        P = Page(b, mock)
        P.ctx.add_init_script("localStorage.setItem('ke_layout', %r);" % saved)
        P.ctx.add_init_script(seen)
        P.pg.emulate_media(color_scheme=device)
        P.goto("home", 900)
        first = P.pg.evaluate("window.__first")
        ok("1.201.16: %s: the page is painted that way from the first moment" % name, first and first[:2] == want and not P.errors, (first, P.errors))
        ok("... and the wait's logo is gone once the page is drawn", P.pg.locator(".boot-wait").count() == 0 and P.pg.locator(".oui-card").count() > 0)
        P.close()

    low, plain, close = [], [], []
    for look in LOOK_IDS:
        for mode in ("dark", "light"):
            mock.reset()
            P = Page(b, mock)
            P.ctx.add_init_script("localStorage.setItem('ke_layout', JSON.stringify({ look: '%s', mode: '%s' }))" % (look, mode))
            P.goto("home", 500)
            low += ["%s %s %s %.2f" % (look, mode, name, ratio) for name, ratio in painted(P, mode == "light").items() if ratio < 4.5]
            if look == "dusk":  # 1.201.20: on the look's own solid ground, not on the default grey
                red = P.pg.evaluate(SOFT_RED)
                ok("1.201.20: Dusk %s: the soft red button is a violet red, not a brown one" % mode, red[2] - red[1] >= (8 if mode == "dark" else 4), red)  # on the default grey: 6 and 2
            if look == "aurora":  # its glow drifts: the far end of the drift too
                P.pg.evaluate("() => document.getElementById('probe').remove()")
                P.pg.add_style_tag(content="html body::before { transform: translate(-28.57%, -17.14%) !important; }")
                low += ["%s %s end of the drift %s %.2f" % (look, mode, name, ratio) for name, ratio in painted(P, mode == "light").items() if ratio < 4.5]
            plain += ["%s %s %s" % (look, mode, tone) for tone, same in P.pg.evaluate(BARS) if not same]
            one, two, three = P.pg.evaluate(GREYS)
            close += ["%s %s %s %.2f" % (look, mode, pair, contrast(a, b)) for pair, a, b in (("text / text-2", one, two), ("text-2 / text-3", two, three)) if contrast(a, b) < 1.25]
            P.close()
    ok("1.201.16: in every look, dark and light, the three greys stay apart (1.25 to 1 from one to the next)", not close, "; ".join(close))
    ok("1.201.16: in every look, dark and light, the third grey and the status colours can be read (4.5 to 1) on the page, on a card and on an amber box", not low, "; ".join(low))
    print("\n".join(low))
    ok("... a warning bar and a danger bar have their own colour in every look, not the accent's", not plain, plain)
    b.close()

print("%d FAIL" % len(FAILS))
sys.exit(1 if FAILS else 0)
