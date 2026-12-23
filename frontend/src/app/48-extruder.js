/* ============================================================================
   48 · EXTRUDER CARD (Controllo tab)
   Hotend tile, one-tap macros, and manual extrusion / retraction with a
   configurable length and speed.
   ========================================================================== */

/** The one-tap buttons: what each one runs comes from Settings → Printer functions (16a-printer-functions.js). */
const EXTRUDER_MACROS = [
  { id: "park", label: tx("Park") },
  { id: "wipe", label: tx("Wipe") },
  { id: "load", label: tx("Load filament") },
  { id: "unload", label: tx("Unload filament") },
];
const EXTRUDE_LENGTH_PRESETS_MM = [50, 25, 10, 5, 1];
const EXTRUDE_SPEED_PRESETS_MM_S = [10, 5, 2, 1];

/** Number input with unit and a row of preset chips. */
function PresetField({ title, unit, value, onChange, presets }) {
  const captionId = React.useId();
  return h(
    "div",
    { className: "oui-tile preset-field" },
    h("div", { className: "oui-label mb-2", id: captionId }, title),
    h(
      "div",
      { className: "flex items-center gap-2 min-w-0" },
      h("input", {
        type: "number",
        value,
        onChange: (e) => onChange(parseFloat(e.target.value) || 0),
        className: "oui-field oui-field--num preset-field__input",
        "aria-labelledby": captionId,
      }),
      h("span", { className: "oui-label shrink-0" }, unit),
    ),
    h(
      "div",
      { className: "preset-chips" },
      presets.map((preset) => h("button", { key: preset, onClick: () => onChange(preset), className: cx("oui-chip", value === preset && "is-selected") }, preset)),
    ),
  );
}

function ExtruderCard({ hotend, onGcode, onEditTemperature }) {
  const functions = usePrinterFunctions();
  const buttons = EXTRUDER_MACROS.filter((macro) => functions[macro.id].command);
  const [lengthMm, setLengthMm] = useState(5);
  const [speedMmS, setSpeedMmS] = useState(10);

  /** direction: 1 = extrude, -1 = retract */
  const moveFilament = (direction) => {
    onGcode(`G91\nG1 E${direction * lengthMm} F${speedMmS * 60}\nG90`, direction === 1 ? tx("Extrude {length}mm @ {speed}mm/s", { length: lengthMm, speed: speedMmS }) : tx("Retract {length}mm", { length: lengthMm }));
  };

  return h(
    Card,
    { cardId: "extruder" },
    h(CardHeader, { title: tx("Extruder") }),
    h(
      "div",
      { className: "grid grid-cols-2 mb-4 w-full" },
      h(HeaterTile, { kind: "hotend", heater: hotend, onEdit: () => onEditTemperature("hotend", hotend.target), className: "h-full" }),
      h(
        "div",
        { className: cx("extruder-macros grid h-full gap-2", buttons.length === 1 ? "grid-cols-1" : "grid-cols-2") }, // 1.101: one macro fills the half width; 1.198.17: buttons, not tiles as tall as the heater
        buttons.map((macro) =>
          h(
            "button",
            {
              key: macro.id,
              "data-function": macro.id,
              onClick: () => {
                onGcode(functions[macro.id].command, macro.label);
              },
              className: "oui-btn oui-btn--sm extruder-macro",
            },
            macro.label,
          ),
        ),
      ),
    ),
    h(
      "div",
      { className: "extruder-fields grid w-full max-w-full" },
      h(PresetField, { title: tx("Filament length"), unit: "mm", value: lengthMm, onChange: setLengthMm, presets: EXTRUDE_LENGTH_PRESETS_MM }),
      h(PresetField, { title: tx("Extrusion feedrate"), unit: "mm/s", value: speedMmS, onChange: setSpeedMmS, presets: EXTRUDE_SPEED_PRESETS_MM_S }),
    ),
    h(
      "div",
      { className: "oui-btn-row mt-4" },
      h("button", { onClick: () => moveFilament(-1), className: "oui-btn" }, h("span", null, "↑"), " " + tx("Retract")),
      h("button", { onClick: () => moveFilament(1), className: "oui-btn" }, h("span", null, "↓"), " " + tx("Extrude")),
    ),
  );
}
