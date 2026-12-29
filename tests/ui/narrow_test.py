"""Release 1.55.3 (roadmap 8): nothing sticks out of its card on a narrow phone. Every page (Home, Control, Files with
history and timelapse, Config, System) with every optional card on (more sensors, power devices, Spoolman, the queue, the
timelapse, a print going on), at 320 and 390 px: no element reaches past the edge of its card, and no page scrolls
sideways. Against the mock.
Usage: narrow_test.py <html> <outdir> <port>
The same file also holds the checks of the former narrow_small_test.py (1.188.4, interface audit, findings 10 to 17): narrow screens and small looks. Next prints keep the file name readable at 320 px, one-word settings titles fit, inline code breaks only when it must, the computer's file actions are in view at 800 px high, a disabled main button is faded, the history numbers are whole at 320 px, the editor's search panel and the log AI panel are readable."""
import json
import os
import sys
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


JS = """() => { const out = []; const vw = document.documentElement.clientWidth;
  for (const card of document.querySelectorAll('.oui-card, .set-group, .sheet-card')) {
    const cr = card.getBoundingClientRect(); if (cr.width === 0) continue;
    for (const el of card.querySelectorAll('button, a, input, span, div, img, svg, canvas')) {
      const r = el.getBoundingClientRect(); if (r.width === 0 || r.height === 0) continue;
      const cs = getComputedStyle(el); if (cs.position === 'fixed' || cs.visibility === 'hidden') continue;
      let p = el.parentElement, clipped = false; while (p && p !== card) { const s = getComputedStyle(p); if (s.overflowX !== 'visible' || s.overflow !== 'visible') { clipped = true; break; } p = p.parentElement; }
      if (clipped) continue;
      if (r.right > cr.right + 1.5 || r.left < cr.left - 1.5) out.push([(card.getAttribute('data-card') || card.className).slice(0, 40), (el.className && el.className.baseVal === undefined ? el.className : el.tagName).toString().slice(0, 50), Math.round(r.left), Math.round(r.right), Math.round(cr.left), Math.round(cr.right), (el.innerText || '').slice(0, 30)]);
    }
  }
  return { page: document.documentElement.scrollWidth > vw, out: out.slice(0, 12) }; }"""

with sync_playwright() as p:
    b = p.chromium.launch()
    # 1.86: in Spanish too (longer words than Italian)
    for lang, w in (("it-IT", 320), ("it-IT", 390), ("es-ES", 320), ("es-ES", 390), ("de-DE", 320), ("de-DE", 390), ("fr-FR", 320), ("fr-FR", 390), ("pt-BR", 320), ("pt-BR", 390), ("pl-PL", 320), ("pl-PL", 390), ("zh-CN", 320), ("zh-CN", 390), ("ru-RU", 320), ("ru-RU", 390), ("uk-UA", 320), ("uk-UA", 390), ("nl-NL", 320), ("nl-NL", 390), ("cs-CZ", 320), ("cs-CZ", 390), ("ja-JP", 320), ("ja-JP", 390), ("tr-TR", 320), ("tr-TR", 390)):
        mock.reset()
        mock.set(extra_temps=True, power_on=True, extra_devices=True, spoolman_on=True, queue_on=True, timelapse_on=True, printing=True,
                 queue=[{"filename": "Benchy_0.2mm_PLA.gcode", "job_id": "1", "time_added": 1}])
        P = Page(b, mock, w, 800, locale=lang)
        if lang == "es-ES":
            P.goto("home", 2600)
            ok("[%d] es: the page is in Spanish" % w, P.pg.evaluate("document.documentElement.lang") == "es" and P.pg.locator('.app-header button[aria-label="Ajustes"]').count() == 1 and "Calentadores" in P.pg.locator("body").inner_text())
        if lang == "de-DE":
            P.goto("home", 2600)
            ok("[%d] de: the page is in German" % w, P.pg.evaluate("document.documentElement.lang") == "de" and P.pg.locator('.app-header button[aria-label="Einstellungen"]').count() == 1 and "Heizungen" in P.pg.locator("body").inner_text())
        if lang == "fr-FR":
            P.goto("home", 2600)
            ok("[%d] fr: the page is in French" % w, P.pg.evaluate("document.documentElement.lang") == "fr" and P.pg.locator('.app-header button[aria-label="Réglages"]').count() == 1 and "Chauffages" in P.pg.locator("body").inner_text())
        if lang == "pt-BR":
            P.goto("home", 2600)
            ok("[%d] pt: the page is in Portuguese" % w, P.pg.evaluate("document.documentElement.lang") == "pt" and P.pg.locator('.app-header button[aria-label="Configurações"]').count() == 1 and "Aquecedores" in P.pg.locator("body").inner_text())
        if lang == "pl-PL":
            P.goto("home", 2600)
            ok("[%d] pl: the page is in Polish" % w, P.pg.evaluate("document.documentElement.lang") == "pl" and P.pg.locator('.app-header button[aria-label="Ustawienia"]').count() == 1 and "Grzałki" in P.pg.locator("body").inner_text())
        if lang == "zh-CN":
            P.goto("home", 2600)
            ok("[%d] zh: the page is in Simplified Chinese" % w, P.pg.evaluate("document.documentElement.lang") == "zh" and P.pg.locator('.app-header button[aria-label="设置"]').count() == 1 and "加热器" in P.pg.locator("body").inner_text())
        if lang == "ru-RU":
            P.goto("home", 2600)
            ok("[%d] ru: the page is in Russian" % w, P.pg.evaluate("document.documentElement.lang") == "ru" and P.pg.locator('.app-header button[aria-label="Настройки"]').count() == 1 and "Нагреватели" in P.pg.locator("body").inner_text())
        if lang == "uk-UA":
            P.goto("home", 2600)
            ok("[%d] uk: the page is in Ukrainian" % w, P.pg.evaluate("document.documentElement.lang") == "uk" and P.pg.locator('.app-header button[aria-label="Налаштування"]').count() == 1 and "Нагрівачі" in P.pg.locator("body").inner_text())
        if lang == "nl-NL":
            P.goto("home", 2600)
            ok("1.173.0: [%d] nl: the page is in Dutch" % w, P.pg.evaluate("document.documentElement.lang") == "nl" and P.pg.locator('.app-header button[aria-label="Instellingen"]').count() == 1 and "Verwarmingen" in P.pg.locator("body").inner_text())
        if lang == "cs-CZ":
            P.goto("home", 2600)
            ok("1.173.0: [%d] cs: the page is in Czech" % w, P.pg.evaluate("document.documentElement.lang") == "cs" and P.pg.locator('.app-header button[aria-label="Nastavení"]').count() == 1 and "Topení" in P.pg.locator("body").inner_text())
        if lang == "ja-JP":
            P.goto("home", 2600)
            ok("1.173.0: [%d] ja: the page is in Japanese" % w, P.pg.evaluate("document.documentElement.lang") == "ja" and P.pg.locator('.app-header button[aria-label="設定"]').count() == 1 and "ヒーター" in P.pg.locator("body").inner_text())
        if lang == "tr-TR":
            P.goto("home", 2600)
            ok("1.173.0: [%d] tr: the page is in Turkish" % w, P.pg.evaluate("document.documentElement.lang") == "tr" and P.pg.locator('.app-header button[aria-label="Ayarlar"]').count() == 1 and "Isıtıcılar" in P.pg.locator("body").inner_text())
        tag = "" if lang == "it-IT" else " " + lang[:2]
        for tab in ("home", "controllo", "files", "config", "sistema"):
            P.goto(tab, 2600)
            r = P.pg.evaluate(JS)
            ok("[%d%s] %s: nothing out of its card, no sideways scroll" % (w, tag, tab), not r["page"] and not r["out"], json.dumps(r, ensure_ascii=False))
        for section in ("history", "timelapse"):
            P.goto("files", 1500)
            P.pg.locator('[data-files-section="%s"]' % section).click()
            P.pg.wait_for_timeout(1500)
            r = P.pg.evaluate(JS)
            ok("[%d%s] files / %s: nothing out of its card" % (w, tag, section), not r["page"] and not r["out"], json.dumps(r, ensure_ascii=False))
        P.close()
    b.close()



def part_narrow_small():


    def ok(name, cond, extra=""):
        if not cond:
            FAILS.append(name)
        print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


    QUEUE = dict(queue_on=True, queue=[{"filename": "Benchy_0.2mm_PLA.gcode", "job_id": "1", "time_added": 1}])


    def fresh(b, w, h, tab="home", locale="en-US", wait=2200, **st):
        mock.reset()
        if st:
            mock.set(**st)
        P = Page(b, mock, w, h, locale=locale)
        P.goto(tab, wait)
        return P


    with sync_playwright() as p:
        b = p.chromium.launch()

        # 10: next prints at 320 px
        P = fresh(b, 320, 700, **QUEUE)
        P.pg.wait_for_selector(".home-next__name")
        w = P.pg.evaluate("() => [...document.querySelectorAll('.home-next__name')].map((e) => e.getBoundingClientRect().width)")
        ok("1.188.4: next prints at 320 px: every name box is 150 px or more", w and min(w) >= 150, w)
        named = P.pg.evaluate("() => [...document.querySelectorAll('.home-next button')].every((b) => b.getAttribute('aria-label'))")
        ok("1.188.4: ... and the icon-only buttons keep their name", named)
        P.close()
        P = fresh(b, 390, 700, **QUEUE)
        ok("1.188.4: at 390 px the button still shows its word", "Print" in P.pg.locator(".home-recent__row button").first.inner_text())
        P.close()

        # 11: settings titles at 320 px, in the longest languages
        for loc, label in (("it-IT", "Impostazioni"), ("de-DE", "Einstellungen")):
            P = fresh(b, 320, 700, locale=loc)
            P.pg.click('.app-header button[aria-label="%s"]' % label)
            P.pg.wait_for_selector(".drawer")
            P.settle(500)
            pages = [e.get_attribute("data-page") for e in P.pg.locator(".drawer .set-entry[data-page]").all()]
            cut, out = [], []
            for name in pages:
                P.pg.click('.drawer .set-entry[data-page="%s"]' % name)
                P.settle(500)
                out += P.pg.evaluate("() => [...document.querySelectorAll('.drawer .help-btn--small')].filter((e) => e.getBoundingClientRect().right > e.parentElement.getBoundingClientRect().right + 1).map((e) => e.parentElement.textContent)")
                t = P.pg.evaluate("() => { const e = document.querySelector('.drawer__title'); return e ? [e.textContent, e.scrollWidth - e.clientWidth, e.clientHeight > parseFloat(getComputedStyle(e).fontSize) * 1.6] : null; }")
                if t and (t[1] > 1 or (loc == 'de-DE' and t[2] and ' ' not in t[0])):  # German: one line, no split word
                    cut.append(t)
                P.goto("home", 800)
                P.pg.click('.app-header button[aria-label="%s"]' % label)
                P.pg.wait_for_selector(".drawer")
            ok("1.188.4: %s at 320 px: no settings title is cut" % loc, pages and not cut, cut)
            ok("1.208.0: %s at 320 px: the «?» of a group stays within its title" % loc, pages and not out, out)
            P.close()

        # 12: inline code breaks only a word that does not fit
        P = fresh(b, 320, 700)
        P.pg.evaluate("() => { document.body.insertAdjacentHTML('beforeend', '<div class=\"set-group__note\"><code id=\"c1\">x</code></div><div class=\"set-status\"><code id=\"c2\">x</code></div>'); }")
        wb = P.pg.evaluate("() => ['c1', 'c2'].map((i) => getComputedStyle(document.getElementById(i)).wordBreak)")
        ok("1.188.4: inline code does not use break-all", "break-all" not in wb, wb)
        P.close()

        # 13: the file's actions are in view at 1280 x 800
        P = fresh(b, 1280, 800, tab="files")
        P.pg.wait_for_selector(".desk-detail__actions")
        r = P.pg.evaluate("""() => { const a = document.querySelector('.desk-detail__actions').getBoundingClientRect();
            let c = document.querySelector('.desk-detail'); while (c && c.scrollHeight <= c.clientHeight + 1) c = c.parentElement;
            const box = (c || document.documentElement).getBoundingClientRect(); return { bottom: a.bottom, limit: c ? box.bottom : innerHeight, scrolls: !!c }; }""")
        ok("1.188.4: the computer's file actions fit without scrolling at 800 px high", r["bottom"] <= r["limit"] + 1 and not r["scrolls"], r)
        P.close()

        # 14: a disabled main button is faded
        P = fresh(b, 390, 700)
        P.pg.evaluate("() => { document.body.insertAdjacentHTML('beforeend', '<button id=\"dp\" class=\"oui-btn oui-btn--primary\" disabled>x</button><button id=\"dn\" class=\"oui-btn oui-btn--primary\">x</button>'); }")
        o = P.pg.evaluate("() => { const s = (i) => getComputedStyle(document.getElementById(i)); return [+s('dp').opacity, s('dp').backgroundColor, s('dn').backgroundColor]; }")
        ok("1.188.4: a disabled main button no longer has the filled accent look", o[0] <= 0.5 and o[1] != o[2], o)
        P.close()

        # 15: history statistics whole at 320 px
        P = fresh(b, 320, 700, tab="files")
        P.pg.locator('[data-files-section="history"]').click()
        P.pg.wait_for_selector(".history-stat__value")
        P.settle(500)
        cut = P.pg.evaluate("() => [...document.querySelectorAll('.history-stat__value')].filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.textContent)")
        ok("1.188.4: history numbers are not cut at 320 px", not cut, cut)
        P.close()

        # 17: notes in the AI-for-the-logs panel
        P = fresh(b, 390, 800, tab="sistema")
        P.pg.locator("[data-logs-gear]").click()
        P.pg.wait_for_selector("[data-logs-settings] .oui-caption")
        P.settle(600)
        # --oui-text-3 measured 4.15:1 on this surface; the notes use --oui-text-2
        c = P.pg.evaluate("""() => { const t = document.createElement('i'); t.style.color = 'var(--oui-text-3)'; document.body.appendChild(t);
            const weak = getComputedStyle(t).color; t.remove();
            return [...document.querySelectorAll('[data-logs-settings] .oui-caption, [data-logs-settings] .ai-key__status')].map((e) => getComputedStyle(e).color).filter((x) => x === weak).length; }""")
        ok("1.188.4: the notes in the logs' AI panel are not in the pale grey", c == 0, c)
        P.close()
        b.close()




def part_narrow_look():
    """1.201.16: at 320 to 700 px the name is whole; during a print nothing of the AI strip or the queue lies on anything; no button's words are wider than their button."""
    QUEUE = dict(queue_on=True, queue=[{"filename": "Benchy_0.2mm_PLA.gcode", "job_id": "1", "time_added": 1}, {"filename": "Vase_mode.gcode", "job_id": "2", "time_added": 2}])
    # boxes of a button's words that reach past its inside
    WIDE = """() => [...document.querySelectorAll('button, .oui-btn')].filter((b) => b.offsetWidth).flatMap((b) => {
        const q = b.getBoundingClientRect(), walk = document.createTreeWalker(b, NodeFilter.SHOW_TEXT), out = [];
        while (walk.nextNode()) { const e = walk.currentNode.parentElement; if (!walk.currentNode.data.trim() || getComputedStyle(e).position === 'absolute') continue;
          const r = document.createRange(); r.selectNodeContents(walk.currentNode); const t = r.getBoundingClientRect();
          if (t.width && (t.left < q.left - 0.5 || t.right > q.right + 0.5) && !e.closest('.home-next__name, .files-item, [class*=name]')) out.push([String(b.className).slice(0, 40), walk.currentNode.data.trim().slice(0, 30), Math.round(t.width), Math.round(q.width)]); }
        return out; })"""
    # the elements of the AI strip and of the queue's buttons that cross one another
    COVER = """() => { const out = [];
        for (const box of document.querySelectorAll('.home-ai__top, .queue-actions')) { const kids = [...box.children].filter((c) => c.offsetWidth);
          const rects = kids.map((c) => { const r = document.createRange(); r.selectNodeContents(c); return c.matches('button, .oui-badge') ? c.getBoundingClientRect() : r.getBoundingClientRect(); });
          for (let i = 0; i < kids.length; i++) for (let j = i + 1; j < kids.length; j++) { const a = rects[i], b = rects[j];
            if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) out.push([kids[i].textContent, kids[j].textContent]); }
          for (const k of kids) if (k.scrollWidth > k.clientWidth + 1 && k.clientWidth) out.push(['wider than its box', k.textContent]); }
        return out; }"""
    # the tab bar: the names' glyphs against each other and the bar, and the marker against its tab
    NAV = """() => { const bar = document.querySelector('.bottom-nav').getBoundingClientRect(), out = [];
        const t = [...document.querySelectorAll('.bottom-nav__label')].map((e) => { const r = document.createRange(); r.selectNodeContents(e); const q = r.getBoundingClientRect(); return [e.textContent, q.left, q.right]; });
        t.forEach(([n, l, r], i) => { if (l < bar.left || r > bar.right) out.push(['out of the bar', n]); if (i && l - t[i - 1][2] < 2) out.push(['close', t[i - 1][0], n, Math.round((l - t[i - 1][2]) * 10) / 10]); });
        const pill = document.querySelector('.bottom-nav__pill').getBoundingClientRect(), tab = document.querySelector('.bottom-nav__tab.is-active').getBoundingClientRect();
        if (Math.abs(pill.left - tab.left) > 1 || Math.abs(pill.width - tab.width) > 1) out.push(['marker', Math.round(pill.left - tab.left), Math.round(pill.width - tab.width)]);
        return out; }"""
    # the words of the temperature list's heading
    HEAD = """() => { const c = [...document.querySelectorAll('.temp-row--head > span')].filter((e) => e.offsetWidth).map((e) => { const r = document.createRange(); r.selectNodeContents(e); const q = r.getBoundingClientRect(); return [e.textContent, q.left, q.right]; });
        return c.length ? c.slice(1).map((x, i) => [c[i][0], x[0], Math.round((x[1] - c[i][2]) * 10) / 10]).filter((x) => x[2] < 4) : [['no heading']]; }"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        for light in (False, True):
            mock.reset()
            P = Page(b, mock, 320, 700, wide_font=True)
            if light:
                P.ctx.add_init_script("localStorage.setItem('ke_layout', JSON.stringify({mode: 'light'}))")
            P.goto("home", 1500)
            cut = []
            for w in range(320, 701, 5):
                P.pg.set_viewport_size({"width": w, "height": 700})
                P.settle(60)
                over = P.pg.evaluate("() => { const e = document.querySelector('.app-header__name'); return e.scrollWidth - e.clientWidth; }")
                if over > 0:
                    cut.append((w, over))
            ok("1.201.16: the name in the top bar is whole at every width from 320 to 700 px (%s)" % ("light" if light else "dark"), not cut, cut)
            P.close()
        cut = []
        for loc, label in (("it-IT", "Impostazioni"), ("de-DE", "Einstellungen")):
            for look in ("oneui", "dusk", "phosphor", "visor"):
                mock.reset()
                P = Page(b, mock, 360, 800, locale=loc, wide_font=True)
                P.ctx.add_init_script("localStorage.setItem('ke_layout', JSON.stringify({look: '%s'}))" % look)
                P.goto("home", 900)
                P.pg.click('.app-header button[aria-label="%s"]' % label)
                P.pg.wait_for_selector(".drawer__title")
                P.settle(500)
                if P.pg.evaluate("() => { const e = document.querySelector('.drawer__title'); return e.scrollWidth - e.clientWidth; }") > 1:
                    cut.append((loc, look))
                P.close()
        ok("1.201.16: at 360 px the settings title is whole, in the wide looks too", not cut, cut)
        bad, wide, nav, head = [], [], [], []
        for loc in ("en-US", "it-IT", "de-DE", "fr-FR", "es-ES", "pt-BR", "pl-PL", "ru-RU", "uk-UA", "zh-CN", "nl-NL", "cs-CZ", "ja-JP", "tr-TR"):
            mock.reset()
            mock.set(printing=True, **QUEUE)
            P = Page(b, mock, 320, 800, locale=loc, wide_font=True)
            P.goto("home", 1800)
            for w in (320, 360, 390):
                P.pg.set_viewport_size({"width": w, "height": 800})
                P.settle(250)
                bad += [(loc, w) + tuple(x) for x in P.pg.evaluate(COVER)]
                # the tab bar has its own check below: a long name may use its tab's padding, never come near its neighbour
                wide += [(loc, w) + tuple(x) for x in P.pg.evaluate(WIDE) if not x[0].startswith('bottom-nav')]
                nav += [(loc, w) + tuple(x) for x in P.pg.evaluate(NAV)]
                head += [(loc, w) + tuple(x) for x in P.pg.evaluate(HEAD)]
            P.close()
        ok("1.201.16: during a print nothing of the AI strip or the queue covers anything at 320, 360 and 390 px, in the 14 languages", not bad, bad)
        ok("1.201.16: ... and no button of Home has words wider than itself", not wide, wide)
        ok("1.201.16: ... the tab bar's names are 2 px or more apart and inside the bar, the marker on its tab, in the 14 languages", not nav, nav)
        mock.reset()
        P = Page(b, mock, 390, 800, wide_font=True)
        P.goto("home", 1800)
        r = P.pg.evaluate("() => [document.querySelector('.bottom-nav').getBoundingClientRect().width, document.querySelector('.oui-card').getBoundingClientRect().width]")
        ok("1.201.16: ... in the temperature list's heading no two words are closer than 4 px", not head, head)
        ok("1.201.16: in Italian at 390 px the tab bar is as wide as the cards", abs(r[0] - r[1]) < 1, r)
        P.close()
        wide = []
        for w, h in ((360, 800), (1100, 900)):
            mock.reset()
            mock.set(extra_temps=True, power_on=True, extra_devices=True, spoolman_on=True, timelapse_on=True, printing=True, **QUEUE)
            P = Page(b, mock, w, h, locale="de-DE", wide_font=True)
            for tab in ("home", "controllo", "files", "config", "sistema"):
                P.goto(tab, 1800)
                wide += [(w, tab) + tuple(x) for x in P.pg.evaluate(WIDE)]
            P.close()
        ok("1.201.16: in German at 360 and 1100 px no button has words wider than itself", not wide, wide)
        # 1.208.3: paused by an alarm (its question, the Movement card), and a file's actions on a small phone
        wide, tall = [], []
        for loc in ("it-IT", "de-DE", "pl-PL", "ru-RU"):
            mock.reset()
            mock.set(printing=True, paused=True, analysis_action="PAUSE")
            P = Page(b, mock, 320, 568, locale=loc, wide_font=True)
            P.goto("home", 1800)
            asked = P.pg.locator("[data-ai-question] button.oui-btn").count()
            wide += [(loc,) + tuple(x) for x in P.pg.evaluate(WIDE) if not x[0].startswith("bottom-nav")] + ([] if asked == 3 else [(loc, "no question", asked)])
            P.goto("files", 1500)
            P.pg.locator("text=Bracket.gcode").first.click(button="right")
            P.pg.wait_for_selector(".sheet-overlay--actions"); P.settle(500)
            last = P.pg.locator(".file-sheet__actions > :last-child"); last.scroll_into_view_if_needed()
            r = P.pg.evaluate("() => [document.querySelector('.sheet-overlay--actions .sheet-card'), document.querySelector('.file-sheet__actions > :last-child'), document.querySelector('.sheet-footer')].map((e) => { const q = e.getBoundingClientRect(); return [Math.round(q.top), Math.round(q.bottom)]; })")
            if r[0][0] < 0 or r[0][1] > 568 or r[1][1] > r[2][0]:
                tall.append((loc, r))
            P.close()
        ok("1.208.3: paused by an AI alarm, no button has words wider than itself at 320 px", not wide, wide)
        ok("1.208.3: on a small phone (320 x 568) a file's actions stay on the screen, the last one within reach", not tall, tall)
        b.close()



part_narrow_small()
part_narrow_look()
print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)

