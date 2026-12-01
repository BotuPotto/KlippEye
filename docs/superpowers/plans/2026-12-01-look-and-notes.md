# Look rules and the owner's notes of 23 Nov: plan (1 Dec 2026)

The owner's decisions of 1 Dec:
- the branch `secure-name` goes (he deletes it on GitHub: the proxy refuses Claude's delete);
- the notes of 23 Nov (CLAUDE.md section 8, items 2, 4, 5) are to be done;
- the look proposals waiting in CLAUDE.md are to be done, following the rules of five short videos he sent
  (summarised below in our own words; the videos are not in the repo).

Every task is one PR, built on the one before, done by one agent at a time, with the CLAUDE.md rules (ponytail, a test
that fails first, 9 languages, CHANGELOG, build the page, desktop and phone both checked, CI's DejaVu font).

## The rules (from the videos)

**R1. Concentric radii.** A rounded box inside a rounded box shares the corner's centre: inner radius = outer radius −
border − gap. It never goes below a floor (half the outer radius or the inner element's own small radius); when the gap
is large (inner radius would reach 0), the inner element keeps its own radius. Applies to every nested surface: a tile
in a card, a button in a tile, a field in a card, a well in a card, a chip in a field.

**R2. Dropdowns.** The trigger looks clickable (a real height, a visible outline (not on the top bar's printer name: the owner's choice, 1.163.3), a hover state, a chevron); the menu flips
upward when there is no room below; full keyboard (arrows move, Enter picks, Escape closes, focus returns to the trigger);
more than 10 items gets a search field at the top (type to filter); opening takes about 150 ms (not instant, not slow).

**R3. File upload.** While dragging, the drop area answers before the drop: border, glow and words («Release to upload»,
the file's name and size). Progress is honest: percent, time left, speed, never a lone spinner. A failure at 90% keeps the
file and offers «Retry» in the row (never start over). After upload the row shows what arrived (type, size, a preview
when it is a picture). Several files: each its own row and its own bar; one failure never blocks the others.

**R4. Small motions.** A button that changes (Copy → Copied) morphs its width and icon instead of swapping; a field's label
floats up and shrinks instead of vanishing; a line between steps fills in about 400 ms and the next step wakes; a removed
row flies out and the gap closes (about 400 ms); a dragged picture follows the finger 1:1 and springs home. Uses the
existing `--oui-spring` and durations; nothing animates at rest; reduced motion respected.

**R5. Laws.**
- Closure: a horizontal list that scrolls lets the next card peek (part of it visible), so it reads as «swipe».
- Figure-ground: a dialog dims and blurs what is behind (already the rule for layers; check every layer does it).
- Banner blindness: a warning that matters sits inside the content it is about (inline, at the line it concerns),
  not as a banner at the top that looks like an ad.
- Parkinson's law: shrink the task: fill in what is already known (defaults from the printer, last used values),
  ask for the fewest fields.
- Connectedness: steps in a sequence are joined by a line (wizards, calibration steps, print stages).
- Choice overload: show few options up front (the common ones), the rest behind «More».

## The look proposals already waiting (CLAUDE.md «Dashboard look», «Home by moment»)

- AI state and score strip under the camera on Home.
- The print card's two big figures: ends at, time left.
- Temperatures folded during a print.
- No ALL-CAPS labels (9 `text-transform: uppercase` left in the CSS).
- The hand-written colours (293 outside the tokens) moved onto `--oui-*` tokens.
- New Home cards by moment: next in queue, recent files, filament load/unload and park in a pause, speed/flow on Home;
  the computer's layout (cards set aside go to the side column).

## Tasks, in order

1. **Rules in CLAUDE.md** (this PR): the rules above become part of the design system (section 5).
2. **Concentric radii and tokens** (R1, uppercase labels, hand-written colours): radius tokens computed from the parent
   (`calc()` with the padding and border variables), a test that measures nested corners on every page (inner = outer −
   gap within 1 px, or the floor), no `text-transform: uppercase`, colours on tokens (the editor's syntax colours stay).
3. **Dropdowns** (R2): one dropdown component (`app/21-dropdown.js`) with flip, keyboard, search over 10 items, 150 ms;
   every menu of the dashboard uses it; test: open near the bottom flips up, arrows/Enter/Escape, search filters.
4. **Uploads** (R3): file and config uploads (Files page, Config page, drag from the computer) with drag answer, honest
   progress (XHR upload progress: percent, time left, speed), inline retry, per-file rows; test with the mock server
   (slow and failing upload).
5. **Small motions** (R4): Copy buttons, floating labels on text fields, calibration / set-up step line, a removed row
   (queue, history, files), the photo viewer drag; `motion_test` extended.
6. **Laws** (R5): peek in horizontal lists, inline warnings instead of banners where a banner sits at the top for one
   item, defaults filled in forms (heater presets, macro parameters, schedule), step lines, «More» for long option lists.
7. **Home and print card** (the proposals): AI strip under the camera, print card's two big figures, temperatures folded
   while printing, the new Home cards by moment, the computer's side column. Owner sees screenshots before merge (the
   look changes).
8. **Notes of 23 Nov, item 2**: measure the monitor without calibration (the whole rectangle vs the outer band) on the
   old camera's recordings with the calibration removed, and on the new camera's; change only if better.
9. **Notes of 23 Nov, item 4**: a written study (docs/superpowers/specs/) of per-printer learning on the Pi (what the
   personal layer gives today, measured on the old camera's prints; what more could: fine-tuning the last layer, more
   examples, a per-printer threshold) and of libraries other than OpenCV DNN on a 32-bit Pi (ncnn, tflite-runtime, the
   speed measured where possible); then the change that the numbers support.
10. **Notes of 23 Nov, item 5**: rewrite the guide and features docs for a generic user, English and Italian, with new
    pictures (`tests/ui/docs_screenshots.py`), after tasks 2–7 so the pictures show the new look.

Each task ends with its PR merged when CI is green, CLAUDE.md updated, and a short message to the owner in Italian.
