/* ===========================================================================
   Settings → Materials (1.113): the materials of the temperature window — a
   name, the nozzle's and the bed's temperature, (1.212.0) the chamber's and a
   G-code — the printer's own list
   (shared by every device, like the other settings). The spool in use comes
   from Spoolman by itself and is not in this list.
   ========================================================================= */

/** One line for the menu: the names. */
function materialsSummary(materials) {
  return materials && materials.length ? materials.map((one) => one.name).join(" · ") : tx("None");
}

/** One material: its name and temperatures, saved when a field is left; the bin removes it. `chamber`: show its field. */
function MaterialRow({ material, index, chamber, onChange, onGcode, onRemove }) {
  // the temperatures as the person writes them («210,5»)
  const shown = () => ({ name: material.name, hotend: formatNumber(material.hotend), bed: formatNumber(material.bed), chamber: formatNumber(material.chamber) });
  const [draft, setDraft] = useState(shown);
  const row = useCommitOnLeave((typed) => {
    const name = String(typed.name || "").trim().slice(0, MATERIAL_NAME_MAX);
    const hotend = clamp(parseDecimal(typed.hotend) || 0, 0, MATERIAL_HOTEND_MAX);
    const bed = clamp(parseDecimal(typed.bed) || 0, 0, MATERIAL_BED_MAX);
    const chamber = clamp(parseDecimal(typed.chamber) || 0, 0, MATERIAL_CHAMBER_MAX);
    if (!name) return setDraft(shown()); // a name is needed: the old one comes back
    if (name !== material.name || hotend !== material.hotend || bed !== material.bed || chamber !== material.chamber) onChange({ ...material, name, hotend, bed, chamber });
    else setDraft(shown());
  });
  useEffect(() => {
    setDraft(shown());
    row.type(null);
  }, [material.name, material.hotend, material.bed, material.chamber]);
  const field = (key, extra) =>
    h("input", {
      className: "oui-field material-row__" + key,
      value: draft[key],
      onChange: (event) => {
        const next = { ...draft, [key]: event.target.value };
        setDraft(next);
        row.type(next);
      },
      onBlur: row.save,
      onKeyDown: (event) => event.key === "Enter" && event.target.blur(),
      "data-material-field": key,
      ...extra,
    });
  return h(
    "div",
    { className: "material-row", "data-material": index },
    field("name", { maxLength: MATERIAL_NAME_MAX, "aria-label": tx("Name") }),
    h("label", { className: "material-row__temp" }, field("hotend", { inputMode: "decimal", "aria-label": tx("Nozzle") }), h("span", null, "°")),
    h("label", { className: "material-row__temp" }, field("bed", { inputMode: "decimal", "aria-label": tx("Bed") }), h("span", null, "°")),
    h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm oui-btn--icon", "aria-label": tx("Remove"), "data-material-remove": index, onClick: onRemove }, h(Icons.Trash, { size: 16 })),
    h(
      "div",
      { className: "material-row__more" },
      chamber &&
        h(
          "div",
          { className: "material-row__chamber" },
          h("span", { "aria-hidden": "true" }, tx("Chamber")),
          h("label", { className: "material-row__temp" }, field("chamber", { inputMode: "decimal", "aria-label": tx("Chamber") }), h("span", null, "°")),
        ),
      h(
        "button",
        {
          type: "button",
          className: cx("oui-btn oui-btn--sm", material.gcode ? "oui-btn--accent-soft" : "oui-btn--quiet"),
          "aria-label": (material.gcode ? tx("Edit the G-code") : tx("Write the G-code")) + " · " + material.name,
          "data-material-gcode": index,
          onClick: onGcode,
        },
        h(material.gcode ? Icons.Pencil : Icons.Plus, { size: 16 }),
        "G-code",
      ),
    ),
  );
}

function MaterialsPage() {
  const { settings, update } = useSettings();
  const materials = settings.materials || [];
  const set = (fn) => update((draft) => fn(draft.materials));
  const { chamberHeater } = usePrinterCapabilities();
  const editor = useFunctionEditor();
  const editGcode = (index, name) => {
    const opened = JSON.stringify(materials[index]);
    editor.open(name + " · G-code", materials[index].gcode, async (text) => {
      // a G-code cut at the limit could end in half a command: it is refused instead
      if (text.trim().length > MATERIAL_GCODE_MAX) throw new Error(tx("At most {count} characters", { count: MATERIAL_GCODE_MAX }));
      let found = false;
      // another device may have moved the rows while the editor was open: the only row of that name, or, when several
      // have it, the one still unchanged in its place
      set((list) => {
        const named = list.filter((one) => one.name === name);
        const row = named.length === 1 ? named[0] : JSON.stringify(list[index]) === opened ? list[index] : null;
        if (!row) return;
        row.gcode = text;
        found = true;
      });
      if (!found) throw new Error(tx("This material is no longer in the list."));
    });
  };
  const isDefault = JSON.stringify(materials) === JSON.stringify(MATERIAL_PRESETS);
  return h(
    React.Fragment,
    null,
    h(
      SettingsGroup,
      {
        title: tx("Materials"),
        note: tx("A tap on a material in the temperature window sets the nozzle and the bed together, the chamber if the printer has a chamber heater (0 switches it off), and runs the material's G-code. The temperatures are a starting point: the ones on your spool's label come first."),
      },
      h(
        "div",
        { className: "material-list" },
        h("div", { className: "material-row material-row--head", "aria-hidden": "true" }, h("span", null, tx("Name")), h("span", null, tx("Nozzle")), h("span", null, tx("Bed")), h("span")),
        materials.map((material, index) =>
          h(MaterialRow, {
            key: index, // 1.201.13: not the name: a renamed row stays, and keeps the focus
            material,
            index,
            chamber: Boolean(chamberHeater),
            onGcode: () => editGcode(index, material.name),
            onChange: (value) => set((list) => (list[index] = value)),
            onRemove: () => set((list) => list.splice(index, 1)),
          }),
        ),
      ),
      h(
        "div",
        { className: "oui-btn-row material-actions" },
        materials.length < MATERIALS_MAX &&
          h("button", { type: "button", className: "oui-btn oui-btn--block", "data-material-add": "", onClick: () => set((list) => list.push({ name: tx("New"), hotend: 200, bed: 60, chamber: 0, gcode: "" })) }, h(Icons.Plus, { size: 18 }), tx("Add a material")),
        !isDefault &&
          h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm", "data-material-reset": "", onClick: () => update((draft) => (draft.materials = MATERIAL_PRESETS.map((one) => ({ ...one })))) }, h(Icons.Undo, { size: 16 }), tx("Back to the defaults")),
      ),
    ),
    h(
      "p",
      { className: "set-group__note" },
      tx("With Spoolman, the spool in use is offered first in the temperature window, with the temperatures of its filament (fill «Extruder Temp» and «Bed Temp» of the filament in Spoolman)."),
    ),
    editor.editor,
  );
}
