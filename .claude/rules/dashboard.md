---
paths:
  - "frontend/**"
  - "tests/ui/**"
---

# The dashboard and its browser tests

`frontend/DESIGN.md` has the design system, how `frontend/src/` is laid out and the behaviours that are easy to break:
read it before any change here. The three rules broken most often are in `CLAUDE.md` section 5.

- JavaScript stays within ES2020: the phones' WebView goes no further.
- One English word with two meanings is translated with `txc()` instead of `tx()`.
- A name used only through a spread (`...NAME`) looks unused to a search: build and load the page before calling
  dashboard code dead.
- Left on purpose: native `<select>` for the AI services, their models and the camera files; the 44 px touch area only
  on menu triggers; hand-written colours in `90-looks.css` and in the editor's syntax.

## Running the browser tests

They read the built page, so run `python3 frontend/build.py` first. In a cloud session:

```bash
export PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers
cd tests/ui && python3 motion_test.py ../../frontend/klippeye_frontend.html /tmp/ui-out 9910   # one test
bash tests/ui/run_all.sh                                                                       # all of them, over two hours
cd tests/ui && python3 mock_server.py ../../frontend/klippeye_frontend.html 9910               # the page alone, to look at
```

After a change to the settings pages run `tests/ui/settings_audit.py` too (every language, look and theme).

In the cloud container `settings_test` fails on «a stream that does not come» on `main` as well, because the stream's
address does not answer there as it does elsewhere. CI passes it.

## Writing them

- `Page` has a mouse even at 390 px. What a finger or the keyboard of a phone does is seen only with `Page(…, touch=True)`, and
  the keyboard is a lower window (`set_viewport_size`): that is how 1.206.1 was missed.
- A test that measures a layer or a panel waits for its animation: `P.idle()` in `tests/ui/lib.py`, which leaves out the
  ones that loop forever (the progress sweep, the AI badge).
- CI draws text in DejaVu Sans, wider than the fonts here, and its Chromium has no hyphenation dictionaries. A check that
  something fits opens its `Page` with `wide_font=True`, which draws the page that way (the check of the Outfit brand
  font then fails: ignore that one). Never clamp a name that must stay whole.
- A window or a page with new text is looked at in every language, 320 px wide and on a computer: most of the faults mended
  from 1.208.1 to 1.208.6 were texts cut, or buttons pushed out, in one language or at one width only.
- CI's browser is older (Chromium 141, `playwright` 1.56.0 in `tests.yml`; here 1.63.0). When the focused box becomes
  disabled it sends no `blur` or `focusout`, and old phones do the same: a box that sends its value on leaving must not
  wait for that event once it is locked.
- `traffic_test.py` is close to its limit of 5.0 requests a second with the page idle: a new card must not poll. Read
  once, or on a WebSocket event.
