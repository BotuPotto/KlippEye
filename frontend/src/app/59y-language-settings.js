/* ============================================================================
   59y · SETTINGS: LANGUAGE
   Kept on this device only.
   ========================================================================== */

/* ---- Language ---- */
/** Kept on this device only (each person may want their own); choosing reloads the page in that language. */
function LanguagePage() {
  const choice = savedLanguageChoice();
  const deviceName = I18N_LANGUAGES.find((language) => language.code === deviceLanguage()).name;
  const options = [{ id: "auto", label: tx("Automatic"), detail: tx("The language of this device: {language}", { language: deviceName }) }].concat(I18N_LANGUAGES.map((language) => ({ id: language.code, label: language.name })));
  return h(
    SettingsGroup,
    { title: tx("Language"), note: tx("Only on this device. The page reloads in the chosen language.") },
    h(ChoiceRows, { label: tx("Language"), options, value: choice, onChange: (id) => id !== choice && setLanguageChoice(id) }),
  );
}

/** "Italiano", or "Automatic (English)". */
function languageSummary() {
  const current = I18N_LANGUAGES.find((language) => language.code === LANG).name;
  return savedLanguageChoice() === "auto" ? tx("Automatic ({language})", { language: current }) : current;
}
