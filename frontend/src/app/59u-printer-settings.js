/* ============================================================================
   59u · SETTINGS: PRINTER
   The name and the logo of the top bar and of the browser tab.
   ========================================================================== */

/* ---- Printer ---- */
/** How the top bar and the tab will look: the logo (when there is one) and the name. */
function PrinterPreview({ printer }) {
  return h(
    "div",
    { className: "set-brand-preview", "aria-label": tx("Preview of the top bar") },
    h(PrinterLogo, { id: printer.brand, className: "app-header__logo" }),
    isKlippEyeWordmark(printer) ? h("span", { className: "app-header__name" }, "Klipp", h("span", { className: "app-header__eye" }, "Eye")) : h("span", { className: "app-header__name" }, printerName(printer)),
  );
}

/** 1.67: a webcam's shape ("16:9", "4:3") as a number (width / height), or 16 / 9. */
function cameraRatio(text) {
  const match = /^\s*(\d+(?:\.\d+)?)\s*[:/x]\s*(\d+(?:\.\d+)?)\s*$/.exec(String(text || ""));
  const ratio = match ? Number(match[1]) / Number(match[2]) : 0;
  return ratio > 0.3 && ratio < 4 ? ratio : 16 / 9;
}

function PrinterPage() {
  const { settings, update } = useSettings();
  const logos = usePrinterLogos();
  const printer = settings.printer;
  const brand = printerBrand(printer.brand);
  useEffect(() => {
    loadLogoFiles(true); // a logo file added to the repository since the page opened
  }, []);
  return h(
    React.Fragment,
    null,
    h(SettingsGroup, { title: tx("Preview"), note: tx("This is how the top bar and the browser tab look (title: {title}).", { title: printerName(printer) }) }, h(PrinterPreview, { printer })),
    h(
      SettingsGroup,
      { title: "Logo" },
      h(
        "div",
        { className: "oui-list", role: "radiogroup", "aria-label": "Logo" },
        PRINTER_BRANDS.map((item) =>
          h(
            "button",
            { key: item.id, type: "button", role: "radio", "data-brand": item.id, "aria-checked": item.id === printer.brand, className: cx("set-choice", item.id === printer.brand && "is-selected"), onClick: () => update((draft) => (draft.printer.brand = item.id)) },
            h("span", { className: "set-brand__logo" }, logos[item.id] ? h("img", { src: logos[item.id], alt: "" }) : h("span", { className: "set-brand__none", "aria-hidden": "true" }, "—")),
            h("span", { className: "set-switch__text" }, h("span", { className: "set-switch__title" }, item.label), h("span", { className: "set-switch__detail" }, logos[item.id] ? item.detail : tx("Logo not uploaded yet: only the name is shown (see logos/README.md)"))),
            h("span", { className: "set-choice__tick", "aria-hidden": "true" }, item.id === printer.brand && h(Icons.Check, { size: 18 })),
          ),
        ),
      ),
    ),
    h(
      SettingsGroup,
      { title: tx("Name") },
      h(TextSetting, {
        key: printer.brand,
        label: tx("Printer name"),
        value: printer.name,
        validate: cleanPrinterName,
        placeholder: brand.label,
        error: tx("At most {max} characters: letters, digits, space and . _ - '", { max: PRINTER_NAME_MAX }),
        hint: tx("Shown in the top bar and in the browser tab. Leave it empty to use «{brand}» (example: {brand}.287).", { brand: brand.label }),
        onCommit: (value) => update((draft) => (draft.printer.name = value)),
      }),
    ),
  );
}
