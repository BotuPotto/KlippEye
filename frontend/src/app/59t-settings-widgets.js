/* ============================================================================
   59t · SETTINGS CONTROLS
   The rows and groups every settings page is made of, and the service line (the side panel is 59-settings.js).
   ========================================================================== */

/** A line with a switch: the whole row is the button. */
function SwitchRow({ title, detail, checked, onChange, danger, disabled }) {
  return h(
    "button",
    {
      type: "button",
      role: "switch",
      "aria-checked": checked,
      disabled,
      className: cx("set-switch", checked && "is-on", danger && "set-switch--danger"),
      onClick: () => onChange(!checked),
    },
    h("span", { className: "set-switch__text" }, h("span", { className: "set-switch__title" }, title), detail && h("span", { className: "set-switch__detail" }, detail)),
    h("span", { className: "oui-switch" }, h("span", { className: "oui-switch__knob" })),
  );
}

/** One choice among several, as rows with a tick. */
function ChoiceRows({ options, value, onChange, label }) {
  return h(
    "div",
    { className: "oui-list", role: "radiogroup", "aria-label": label },
    options.map((option) =>
      h(
        "button",
        { key: option.id, type: "button", role: "radio", "aria-checked": option.id === value, className: cx("set-choice", option.id === value && "is-selected"), onClick: () => onChange(option.id) },
        h("span", { className: "set-switch__text" }, h("span", { className: "set-switch__title" }, option.label), option.detail && h("span", { className: "set-switch__detail" }, option.detail)),
        h("span", { className: "set-choice__tick", "aria-hidden": "true" }, option.id === value && h(Icons.Check, { size: 18 })),
      ),
    ),
  );
}

/** A few short choices side by side. */
function ChipChoice({ options, value, onChange, label }) {
  return h(
    "div",
    { className: "set-chips", role: "group", "aria-label": label },
    options.map((option) => h("button", { key: option.id, type: "button", className: cx("oui-chip", option.id === value && "is-selected"), "aria-pressed": option.id === value, onClick: () => onChange(option.id) }, option.label)),
  );
}

/**
 * 1.201.13: what is typed in a field is saved when the field is left, or leaves the page before that (Escape, the phone's
 * back), once. `type(value)` at every change (null: nothing to save), `save()` on blur; `commit(value)` compares it with
 * the saved one. `again(value)` after a save that failed: the next leave writes it once more, unless newer text was typed.
 */
function useCommitOnLeave(commit) {
  const latest = useRef(commit);
  latest.current = commit;
  const typed = useRef(null); // typed and not saved yet
  const last = useRef(null);
  const [field] = useState(() => ({
    type: (value) => (typed.current = last.current = value),
    again: (value) => last.current === value && (typed.current = value),
    save: () => {
      const value = typed.current;
      typed.current = null;
      if (value !== null) latest.current(value);
    },
  }));
  useEffect(() => field.save, []); // the menu closed while typing
  return field;
}

/**
 * A text field that takes what is typed once it is a valid value and the typing has stopped (not at every key: the
 * camera would reload at each step of "192.168.1.17"). `validate(text)` returns the cleaned value or null.
 * A value that is wrong when the field is left goes back to the last good one.
 */
function TextSetting({ label, value, validate, onCommit, hint, error, placeholder, inputMode, id }) {
  const [draft, setDraft] = useState(value);
  const [focused, setFocused] = useState(false);
  const timer = useRef(0);
  const field = useCommitOnLeave((text) => {
    const clean = validate(text);
    if (clean !== null && clean !== value) onCommit(clean);
  });

  useEffect(() => {
    if (!focused) setDraft(value);
  }, [value, focused]);

  const flush = () => {
    clearTimeout(timer.current);
    field.save();
  };
  const change = (text) => {
    setDraft(text);
    field.type(text);
    clearTimeout(timer.current);
    timer.current = setTimeout(flush, SETTINGS_TYPING_MS);
  };
  const invalid = validate(draft) === null;
  return h(
    "label",
    { className: cx("set-field", "set-field--float", (focused || draft !== "") && "is-floated") },
    h("span", { className: "set-field__label" }, label),
    h("input", {
      id,
      className: cx("oui-field", "set-field__input", invalid && "is-invalid"),
      value: draft,
      placeholder,
      inputMode: inputMode || "text",
      autoCapitalize: "off",
      autoCorrect: "off",
      spellCheck: false,
      "aria-invalid": invalid,
      onChange: (event) => change(event.target.value),
      onFocus: () => setFocused(true),
      onBlur: () => {
        flush();
        setFocused(false);
      },
      onKeyDown: (event) => event.key === "Enter" && event.currentTarget.blur(),
    }),
    invalid && error ? h("span", { className: "set-field__error", role: "alert" }, error) : hint && h("span", { className: "set-field__hint" }, hint),
  );
}

/** A group of a settings page; `help` ([page, section]) puts a small "?" next to its title that opens the guide there (59j). */
const SettingsGroup = ({ title, children, note, help }) =>
  h(
    "section",
    { className: "set-group" },
    title && h("div", { className: cx("set-group__label", help && "set-group__label--help") }, h("span", null, title), help && h(HelpButton, { page: help[0], section: help[1], className: "help-btn--small" })),
    children,
    note && h("p", { className: "set-group__note" }, note),
  );

/** What the service on the Raspberry says about itself, as one line. */
function ServiceLine({ status, installCommand }) {
  const now = Date.now() / 1000;
  if (status === undefined) return h("div", { className: "set-status" }, h("span", { className: "set-status__dot" }), tx("Checking the service on the Raspberry…"));
  if (status === null) {
    return h(
      "div",
      { className: "set-status set-status--warn" },
      h("span", { className: "set-status__dot" }),
      h(
        "span",
        { "data-service": "missing" },
        tx("The notification service has not shown up yet. Run once on the Raspberry"),
        " ",
        h("code", null, (installCommand || "bash ~/klippeye/scripts/install.sh") + (backendInstance ? " --instance " + backendInstance : "")),
        " ",
        tx("(it installs it), then check with"),
        " ",
        h("code", null, "klippeye " + (backendInstance ? "--instance " + backendInstance + " " : "") + "status"),
        ". ",
        tx("Without it these choices have no effect."),
      ),
    );
  }
  const age = Math.max(0, now - (Number(status.seen) || 0));
  const alive = age < NOTIFIER_ALIVE_S;
  const when = age < 90 ? tx("just now") : age < 5400 ? tx("{count} min ago", { count: Math.round(age / 60) }) : tx("{count} h ago", { count: Math.round(age / 3600) });
  return h(
    "div",
    { className: cx("set-status", alive ? "set-status--ok" : "set-status--warn") },
    h("span", { className: "set-status__dot" }),
    alive
      ? tx("Notification service running • version {version} • seen {when}", { version: status.version || "?", when })
      : backendInstance
        ? tx("The notification service does not answer (last seen {when}): restart it from Settings → Updates, or check with  klippeye --instance {name} status", { when, name: backendInstance })
        : tx("The notification service does not answer (last seen {when}): restart it from Settings → Updates, or check with  klippeye status", { when }),
  );
}

const ACTION_TEXT = { pause: tx("Last automatic action: print paused"), cancel: tx("Last automatic action: print cancelled") };
/** "Ultima azione automatica: stampa messa in pausa (14:03)" from the service's report, or "". */
function lastActionText(status) {
  const last = status && status.lastAction;
  if (!isPlainObject(last) || !ACTION_TEXT[last.kind]) return "";
  const when = last.at ? new Date(Number(last.at) * 1000).toLocaleString(LOCALE, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";
  return ACTION_TEXT[last.kind] + (last.ok === false ? tx(" (failed)") : "") + (when ? " • " + when : "");
}
