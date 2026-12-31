/* ============================================================================
   43 · HEATERS CARD & TEMPERATURE DIALOG
   Hotend and bed tiles (tap to change the target), then the fan lock and fans.
   ========================================================================== */

const HEATERS = {
  hotend: { label: tx("Nozzle"), icon: HOTEND_ICON_PNG, gcode: "M104 T0 S" },
  bed: { label: tx("Bed"), icon: BED_ICON_PNG, gcode: "M140 S" },
};

/**
 * 1.113: the temperatures of the spool in use, from Spoolman (its filament's «extruder / bed temperature»): null when
 * there is no Spoolman, no spool in use, or the filament has no temperatures. Read when the window opens.
 */
function useActiveSpoolTemps() {
  const [spool, setSpool] = useState(null);
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        if (!(await moonrakerComponents()).has("spoolman")) return;
        const status = await spoolmanApi.status();
        if (status.spool_id === undefined || status.spool_id === null || status.spoolman_connected === false) return;
        const found = await spoolmanApi.spool(Number(status.spool_id));
        const filament = (found && found.filament) || {};
        const hotend = Math.round(Number(filament.settings_extruder_temp) || 0);
        const bed = Math.round(Number(filament.settings_bed_temp) || 0);
        if (!cancelled && hotend > 0) setSpool({ name: filament.material || spoolName(found), hotend, bed, color: spoolColor(found) });
      } catch (error) {}
    })();
    return () => {
      cancelled = true;
    };
  }, []);
  return spool;
}

/** «215,0°», or «–» for a temperature that is not known. */
const tempText = (value, digits) => (value === null ? "–" : formatNumber(value, digits) + "°");

function HeaterTile({ kind, heater, onEdit, className }) {
  const spec = HEATERS[kind];
  const tone = isHot(heater) ? "hot" : "cold";
  return h(
    "button",
    { onClick: onEdit, className: cx("oui-tile heater-tile", "heater-tile--" + tone, className) },
    h(
      "div",
      { className: "heater-tile__top" },
      h("span", { className: "heater-tile__icon" }, h("span", { className: "heater-tile__glyph", style: { "--glyph": `url(${spec.icon})` } })),
      h("span", { className: "heater-tile__name" }, spec.label),
    ),
    h(
      "div",
      { className: "heater-tile__reading" },
      h("span", { className: "oui-value" }, tempText(heater.cur, 1)),
      h("span", { className: "heater-tile__target" }, "/ ", tempText(heater.target)),
    ),
    h("div", { className: "oui-caption ui-hint" }, tx("Tap to change")),
  );
}

/**
 * 1.163.0: while a job prints the heaters card is folded to its header, with the temperatures in it; one tap opens it and
 * it stays open until the job ends. Outside a print it follows the person's own fold (Card).
 */
function useHeatersFold(printing) {
  const [opened, setOpened] = useState(false);
  useEffect(() => {
    if (!printing) setOpened(false);
  }, [printing]);
  return printing ? { collapsed: !opened, toggle: () => setOpened((now) => !now) } : undefined;
}

/** «Nozzle 215° / 220° · Bed 60° / 60°»: what the folded heaters card says in its header. Without `bed`: the nozzle alone. */
const heatersSummary = (hotend, bed) => {
  const one = (kind, heater) => HEATERS[kind].label + " " + tempText(heater.cur === null ? null : Math.round(heater.cur)) + "/" + tempText(heater.target);
  return one("hotend", hotend) + (bed ? " · " + one("bed", bed) : "");
};

function HeatersFansCard({ hotend, bed, onEditTemperature, printing }) {
  const foldState = useHeatersFold(printing);
  const { heaterBed } = usePrinterCapabilities();
  return h(
    Card,
    { cardId: "heaters", foldState },
    h(CardHeader, { title: tx("Heaters and fans"), summary: heatersSummary(hotend, heaterBed && bed) }),
    h(
      "div",
      { className: "grid grid-cols-2 heater-tiles" },
      h(HeaterTile, { kind: "hotend", heater: hotend, onEdit: () => onEditTemperature("hotend", hotend.target) }),
      heaterBed && h(HeaterTile, { kind: "bed", heater: bed, onEdit: () => onEditTemperature("bed", bed.target) }),
    ),
    h(FanList),
  );
}

/* ---------------------------------------------------------------------------
   Temperature dialog (shared by the Home card and the Control page's extruder card)
   ------------------------------------------------------------------------- */
/** 1.162.0: the last temperature set for a heater here, kept on this device. */
const lastTempKey = (kind) => "ke_last_temp_" + kind;
const rememberTemp = (kind, value) => {
  if (Number(value) > 0) storage.set(lastTempKey(kind), String(Number(value)));
};

function useTemperatureDialog() {
  const [dialog, setDialog] = useState({ open: false, kind: "hotend", value: "" });
  const { settings } = useSettings();
  const { heaterBed, chamberHeater } = usePrinterCapabilities();

  /** Opens the dialog for "hotend" or "bed", pre-filled with the current target; when the heater is off, with the last value set here, else the first material's. */
  const edit = (kind, currentTarget) => {
    const first = (settings.materials || [])[0];
    const known = Number(storage.get(lastTempKey(kind))) || (first && first[kind]) || 0;
    const prefill = currentTarget > 0 ? String(currentTarget) : known > 0 ? String(known) : ""; // a number input takes «.» only
    setDialog({ open: true, kind, value: prefill });
  };
  const close = () => setDialog((d) => ({ ...d, open: false }));
  const setValue = (value) => setDialog((d) => ({ ...d, value }));
  const confirm = (target) => {
    rememberTemp(dialog.kind, target);
    runGcode(HEATERS[dialog.kind].gcode + target);
    close();
  };
  /** 1.112: a material: the nozzle and the bed at once; 1.212.0: the chamber and its G-code too (a spool has neither). */
  const material = (preset) => {
    rememberTemp("hotend", preset.hotend);
    if (heaterBed) rememberTemp("bed", preset.bed);
    const lines = [HEATERS.hotend.gcode + preset.hotend];
    if (heaterBed) lines.push(HEATERS.bed.gcode + preset.bed);
    if (chamberHeater && preset.chamber !== undefined) lines.push(tempTargetGcode(chamberHeater, preset.chamber));
    if (preset.gcode) lines.push(preset.gcode);
    runGcode(lines.join("\n"));
    close();
  };
  /** 1.112: this heater off. */
  const off = () => {
    runGcode(HEATERS[dialog.kind].gcode + "0");
    close();
  };
  return { dialog, edit, close, setValue, confirm, material, off };
}

function TemperatureDialog({ dialog, onChange, onClose, onConfirm, onMaterial, onOff, onEditMaterials, maxTemp, onPid, pidLock }) {
  const { settings } = useSettings();
  const { heaterBed, chamberHeater } = usePrinterCapabilities();
  const pair = (hotend, bed) => formatNumber(hotend) + "°" + (heaterBed ? " / " + formatNumber(bed) + "°" : "");
  const also = (preset) =>
    (chamberHeater && preset.chamber > 0 ? " · " + tx("Chamber") + " " + formatNumber(preset.chamber) + "°" : "") + (preset.gcode ? " · G-code" : "");
  const pidSupported = usePidSupported(dialog.kind, dialog.open && Boolean(onPid)); // 1.169.0
  const materials = settings.materials || [];
  const spool = useActiveSpoolTemps(); // 1.113: the spool in use (Spoolman), when its filament has temperatures
  const inputRef = useRef(null);
  useEffect(() => {
    if (!dialog.open) return;
    const timer = setTimeout(() => inputRef.current && inputRef.current.focus(), 100);
    return () => clearTimeout(timer);
  }, [dialog.open]);

  if (!dialog.open) return null;
  const spec = HEATERS[dialog.kind];
  const max = (maxTemp || DEFAULT_MAX_TEMP)[dialog.kind];
  const target = tempTargetNumber(dialog.value, max); // the chart's window has the same check
  const set = () => target !== null && onConfirm(target);
  return h(
    Layer,
    { className: "modal", label: spec.label, onClose: onClose },
    h(
      "div",
      { className: "modal-card", onClick: (e) => e.stopPropagation() },
      h(
        "div",
        { className: "flex items-center justify-between mb-5" },
        h("span", { className: "dialog-title" }, spec.label),
        h("button", { className: "dialog-close", onClick: onClose, "aria-label": tx("Close") }, "✕"),
      ),
      h(
        "div",
        { className: "mb-6" },
        h("label", { className: "oui-label mb-2 block" }, tx("Temperature ") + spec.label.toLowerCase()),
        h(
          "div",
          { className: "flex items-center gap-3" },
          h("input", {
            ref: inputRef,
            type: "number",
            inputMode: "decimal",
            min: 0,
            max,
            placeholder: "0",
            value: dialog.value,
            onChange: (e) => onChange(e.target.value),
            onKeyDown: (e) => e.key === "Enter" && set(),
            className: "oui-field oui-field--num modal-input",
          }),
          h("span", { className: "dialog-unit" }, "°C"),
        ),
        target === null && dialog.value !== "" && h("div", { className: "oui-caption temp-target__error" }, tx("From {min} to {max}", { min: 0, max })),
      ),
      onMaterial &&
        h(
          "div",
          { className: "temp-presets" },
          h(
            "div",
            { className: "temp-presets__head" },
            h("div", { className: "oui-label" }, heaterBed ? tx("Material: nozzle and bed together") : tx("Material")),
            onEditMaterials && h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm", "data-edit-materials": "", onClick: onEditMaterials }, h(Icons.Pencil, { size: 15 }), tx("Edit")),
          ),
          h(
            "div",
            { className: "temp-presets__chips" },
            spool &&
              h(
                "button",
                { type: "button", className: "oui-chip temp-preset temp-preset--spool", "data-temp-preset": "spool", onClick: () => onMaterial(spool) },
                h("span", { className: "temp-preset__name" }, spool.color && h("span", { className: "temp-preset__swatch", style: { background: spool.color } }), spool.name),
                h("span", { className: "temp-preset__values" }, tx("spool in use") + " · " + pair(spool.hotend, spool.bed)),
              ),
            materials.map((preset) =>
              h(
                "button",
                { key: preset.name + preset.hotend + preset.bed, type: "button", className: "oui-chip temp-preset", "data-temp-preset": preset.name, onClick: () => onMaterial(preset) },
                h("span", { className: "temp-preset__name" }, preset.name),
                h("span", { className: "temp-preset__values" }, pair(preset.hotend, preset.bed) + also(preset)),
              ),
            ),
            onOff && h("button", { type: "button", className: "oui-chip temp-preset temp-preset--off", "data-temp-preset": "off", onClick: onOff }, h(Icons.Power, { size: 14 }), txc("heater", "Off")),
          ),
        ),
      pidSupported &&
        h(
          "div",
          { className: "mb-5" },
          h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm", "data-pid-open": "", disabled: Boolean(pidLock), onClick: onPid }, tx("Calibrate PID")),
          pidLock && h("div", { className: "oui-caption ui-hint mt-2", "data-pid-reason": "" }, pidLock),
        ),
      h(
        "div",
        { className: "oui-btn-row" },
        h("button", { className: "oui-btn", onClick: onClose }, tx("Cancel")),
        h("button", { className: "oui-btn oui-btn--primary", disabled: target === null, onClick: set }, tx("Set")),
      ),
    ),
  );
}
