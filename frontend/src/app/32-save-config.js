/* ============================================================================
   32 · SAVE_CONFIG
   The header's save button asks for confirmation, then sends SAVE_CONFIG to
   Klipper (which writes the config and restarts the firmware).
   ========================================================================== */

const SAVE_BUTTON_DIM_MS = 2000;
const SAVE_TOAST_MS = 3000;

/**
 * 1.201.2: one request, never a second one (the top bar and the editor's «Save and restart»). A 4xx is Klipper's refusal
 * and throws its words; an answer, a 5xx or a cut connection counts as sent: Klipper closes to restart.
 */
async function sendSaveConfig() {
  const response = await sendGcode("SAVE_CONFIG").catch(() => null);
  if (response && !response.ok && response.status < 500) throw new Error(await errorMessageOf(response));
}

/** `onRestart()` is called when SAVE_CONFIG is sent and not refused: Klipper is about to restart (the state panel shows the ring at once). */
function useSaveConfig(onRestart = noop) {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const confirm = async () => {
    setBusy(true);
    setDialogOpen(false);
    try {
      await sendSaveConfig();
      toast.notice(tx("SAVE_CONFIG sent - restarting..."), SAVE_TOAST_MS);
      onRestart();
    } catch (error) {
      toast.notice(tx("Failed: ") + error.message, SAVE_TOAST_MS * 2);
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
