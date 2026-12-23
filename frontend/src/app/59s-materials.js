/* ===========================================================================
   Settings → Materials (1.113): the materials of the temperature window — a
   name, the nozzle's and the bed's temperature — the printer's own list
   (shared by every device, like the other settings). The spool in use comes
   from Spoolman by itself and is not in this list.
   ========================================================================= */

/** One line for the menu: the names. */
function materialsSummary(materials) {
  return materials && materials.length ? materials.map((one) => one.name).join(" · ") : tx("None");
}

/** One material: its name and two temperatures, saved when a field is left; the bin removes it. */
function MaterialRow({ material, index, onChange, onRemove }) {
  // the temperatures as the person writes them («210,5»)
  const shown = () => ({ name: material.name, hotend: formatNumber(material.hotend), bed: formatNumber(material.bed) });
  const [draft, setDraft] = useState(shown);
  const row = useCommitOnLeave((typed) => {
    const name = String(typed.name || "").trim().slice(0, MATERIAL_NAME_MAX);
    const hotend = clamp(parseDecimal(typed.hotend) || 0, 0, MATERIAL_HOTEND_MAX);
    const bed = clamp(parseDecimal(typed.bed) || 0, 0, MATERIAL_BED_MAX);
    if (!name) return setDraft(shown()); // a name is needed: the old one comes back
    if (name !== material.name || hotend !== material.hotend || bed !== material.bed) onChange({ name, hotend, bed });
    else setDraft(shown());
  });
  useEffect(() => {
    setDraft(shown());
    row.type(null);
  }, [material.name, material.hotend, material.bed]);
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
  );
}

function MaterialsPage() {
  const { settings, update } = useSettings();
  const materials = settings.materials || [];
  const set = (fn) => update((draft) => fn(draft.materials));
  const isDefault = JSON.stringify(materials) === JSON.stringify(MATERIAL_PRESETS);
  return h(
    React.Fragment,
    null,
    h(
      SettingsGroup,
      {
        title: tx("Materials"),
        note: tx("A tap on a material in the temperature window sets the nozzle and the bed together. The temperatures are a starting point: the ones on your spool's label come first."),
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
            onChange: (value) => set((list) => (list[index] = value)),
            onRemove: () => set((list) => list.splice(index, 1)),
          }),
        ),
      ),
      h(
        "div",
        { className: "oui-btn-row material-actions" },
        materials.length < MATERIALS_MAX &&
          h("button", { type: "button", className: "oui-btn oui-btn--block", "data-material-add": "", onClick: () => set((list) => list.push({ name: tx("New"), hotend: 200, bed: 60 })) }, h(Icons.Plus, { size: 18 }), tx("Add a material")),
        !isDefault &&
          h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm", "data-material-reset": "", onClick: () => update((draft) => (draft.materials = MATERIAL_PRESETS.map((one) => ({ ...one })))) }, h(Icons.Undo, { size: 16 }), tx("Back to the defaults")),
      ),
    ),
    h(
      "p",
      { className: "set-group__note" },
      tx("With Spoolman, the spool in use is offered first in the temperature window, with the temperatures of its filament (fill «Extruder Temp» and «Bed Temp» of the filament in Spoolman)."),
    ),
  );
}
