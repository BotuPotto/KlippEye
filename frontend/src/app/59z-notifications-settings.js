/* ============================================================================
   59z · SETTINGS: NOTIFICATIONS
   Which notifications the phone gets.
   ========================================================================== */

/* ---- Notifications ---- */
function NotificationsPage({ active }) {
  const { settings, update } = useSettings();
  const status = useNotifierStatus(active);
  const channels = useNotifyChannels(active);
  usePrinterCapabilities(); // 1.180.0: shownNotificationKinds() reads it
  return h(
    React.Fragment,
    null,
    h(ServiceLine, { status, installCommand: channels.data && channels.data.install_command }),
    IN_APP_WEBVIEW && h(SettingsGroup, { title: tx("This phone"), help: ["notifications", "app"] }, h(PhoneNotifications, { store: channels })),
    h(SettingsGroup, { title: IN_APP_WEBVIEW ? tx("Other phones (ntfy app, iPhone)") : tx("Where they arrive"), help: ["notifications", IN_APP_WEBVIEW ? "ntfy" : "how"] }, h(NotificationChannels, { store: channels })),
    h(
      SettingsGroup,
      { title: tx("Which notifications to receive"), help: ["notifications", "which"], note: tx("They apply to every phone with the app. Under each one, its text: change it if you like.") },
      h("div", { className: "oui-list" }, shownNotificationKinds().map((kind) => h(NotifyKindRow, { key: kind.id, kind, settings, update }))),
    ),
    h(NotifyRules, { settings, update }),
    h(
      SettingsGroup,
      { title: tx("Language of the notifications"), note: tx("The same for every phone, whatever language the dashboard shows.") },
      h(ChoiceRows, { label: tx("Language of the notifications"), options: I18N_LANGUAGES.map((language) => ({ id: language.code, label: language.name })), value: settings.language, onChange: (id) => update((draft) => (draft.language = id)) }),
    ),
  );
}
