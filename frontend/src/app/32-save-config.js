/* ============================================================================
   32 · SAVE_CONFIG
   The header's save button asks for confirmation, then sends SAVE_CONFIG to
   Klipper (which writes the config and restarts the firmware).
   ========================================================================== */

const SAVE_BUTTON_DIM_MS = 2000;
const SAVE_TOAST_MS = 3000;

/** `onRestart()` is called when SAVE_CONFIG is sent and not refused: Klipper is about to restart (the state panel shows the ring at once). */
function useSaveConfig(onRestart = noop) {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const confirm = async () => {
    setBusy(true);
    setDialogOpen(false);
    // 1.201.2: one request. A 4xx is Klipper's refusal. An answer, a 5xx or a cut connection is «sent»: Klipper closes to restart
    const response = await sendGcode("SAVE_CONFIG").catch(() => null);
    if (response && !response.ok && response.status < 500) toast.notice(tx("Failed: ") + (await errorMessageOf(response)), SAVE_TOAST_MS * 2);
    else {
      toast.notice(tx("SAVE_CONFIG sent - restarting..."), SAVE_TOAST_MS);
      onRestart();
    }
    setTimeout(() => setBusy(false), SAVE_BUTTON_DIM_MS);
  };

  return { dialogOpen, busy, open: () => setDialogOpen(true), close: () => setDialogOpen(false), confirm };
}

function SaveConfigDialog({ open, printing, onConfirm, onCancel }) {
  return h(ConfirmDialog, {
    open,
    tone: printing ? "danger" : "neutral",
    icon: h(Icons.Save),
    title: "SAVE_CONFIG",
    subtitle: printing ? PRINT_WARNING : tx("Save configuration"),
    message: [
      tx("This will run "),
      h("code", { key: "cmd" }, "SAVE_CONFIG"),
      tx(" — Klipper will save the configuration and restart. Confirm?"),
    ],
    confirmLabel: tx("Save"),
    onConfirm,
    onCancel,
  });
}
