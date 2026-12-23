/* ============================================================================
   59v · SETTINGS: CAMERA
   The main camera: shape, flips and the snapshot (the others: 59p-cameras-settings.js).
   ========================================================================== */

/* ---- Camera ---- */
const WEBCAM_SERVICE_METHODS = { mjpegstreamer: "mjpeg", "uv4l-mjpeg": "mjpeg", ipstream: "mjpeg", "mjpegstreamer-adaptive": "adaptive", "webrtc-camerastreamer": "webrtc", iframe: "iframe" };

/** The webcams configured on the printer (Moonraker keeps them), as [{ name, service, method, address, flipH, flipV, fps }]; `method` is "" when this dashboard cannot show that kind. */
async function loadPrinterWebcams() {
  const json = await fetchJson("/server/webcams/list", { timeout: SETTINGS_DB_TIMEOUT_MS });
  const list = json && json.result && Array.isArray(json.result.webcams) ? json.result.webcams : [];
  return list
    .filter((cam) => isPlainObject(cam) && cam.enabled !== false)
    .map((cam) => {
      const method = WEBCAM_SERVICE_METHODS[String(cam.service || "").toLowerCase()] || "";
      const address = cleanCameraAddress(method === "adaptive" ? cam.snapshot_url || cam.stream_url : cam.stream_url);
      return { name: String(cam.name || tx("Camera")), service: String(cam.service || ""), method: address ? method : "", address, snapshot: cleanCameraAddress(cam.snapshot_url) || "", flipH: cam.flip_horizontal === true, flipV: cam.flip_vertical === true, rotation: [90, 180, 270].includes(Number(cam.rotation)) ? Number(cam.rotation) : 0, fps: Number(cam.target_fps) || 0, ratio: cameraRatio(cam.aspect_ratio) };
    });
}

function PrinterWebcamImport({ onPick }) {
  const [state, setState] = useState({ phase: "idle", cams: [], message: "" });
  const load = async () => {
    setState({ phase: "loading", cams: [], message: "" });
    try {
      const cams = await loadPrinterWebcams();
      setState(cams.length ? { phase: "list", cams, message: "" } : { phase: "none", cams: [], message: tx("The printer has no cameras set up.") });
    } catch (error) {
      setState({ phase: "none", cams: [], message: tx("Cannot read the printer's cameras.") });
    }
  };
  return h(
    SettingsGroup,
    { title: tx("From the printer"), note: tx("Takes method and address from the cameras already set up on the printer (Moonraker keeps them).") },
    state.phase === "list"
      ? h(
          "div",
          { className: "oui-list" },
          state.cams.map((cam, index) =>
            h(
              "button",
              { key: index, type: "button", className: "set-choice", disabled: !cam.method, onClick: () => onPick(cam) },
              h("span", { className: "set-switch__text" }, h("span", { className: "set-switch__title" }, cam.name), h("span", { className: "set-switch__detail" }, cam.method ? cam.service + " • " + cam.address : cam.service + tx(" • not supported here"))),
            ),
          ),
        )
      : h("button", { type: "button", className: "oui-btn oui-btn--block", disabled: state.phase === "loading", onClick: load }, h(Icons.Download, { size: 18 }), state.phase === "loading" ? tx("Reading…") : tx("Import from the printer")),
    state.message && h("p", { className: "set-group__note set-group__note--warn", role: "status" }, state.message),
  );
}

/**
 * The camera's single photo (1.23): the AI monitor, the camera calibration and the recordings take it (later the timelapse
 * too). Automatic from the camera's address, or chosen by hand; "Try" shows the photo exactly as the Raspberry gets it.
 */
function SnapshotSetting({ camera, update }) {
  const automatic = defaultSnapshot(camera);
  const [trial, setTrial] = useState(null); // null | { phase: "loading" | "ok" | "error", src, text }
  const tryIt = async () => {
    const address = snapshotAddress(camera);
    setTrial({ phase: "loading" });
    try {
      const response = await fetchFresh("/api/camera/snapshot", { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ url: address }), timeout: 12000 });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        return setTrial({ phase: "error", text: data.error || "HTTP " + response.status });
      }
      const blob = await response.blob();
      setTrial({ phase: "ok", src: URL.createObjectURL(blob), text: response.headers.get("X-Snapshot-Url") || address });
    } catch (error) {
      setTrial({ phase: "error", text: tx("the KlippEye service does not answer") });
    }
  };
  useEffect(() => () => trial && trial.src && URL.revokeObjectURL(trial.src), [trial]);
  return h(
    SettingsGroup,
    { title: tx("Snapshot (single photo)"), help: ["camera", "snapshot"], note: tx("The photo the AI monitor and the camera calibration take. Empty: automatic, from the address above.") },
    h(TextSetting, {
      key: camera.method + "|" + (camera.urls[camera.method] || ""),
      label: tx("Snapshot address"),
      value: camera.snapshot,
      validate: (text) => (typeof text === "string" && text.trim() === "" ? "" : cleanCameraAddress(text)),
      error: tx("Write a path that starts with / (like /webcam/?action=snapshot) or a full address http://…"),
      placeholder: automatic,
      inputMode: "url",
      onCommit: (value) => update((draft) => (draft.camera.snapshot = value)),
    }),
    h("p", { className: "set-group__note", "data-snapshot-now": snapshotAddress(camera) }, camera.snapshot ? tx("In use: {address} (chosen)", { address: camera.snapshot }) : tx("In use: {address} (automatic)", { address: automatic })),
    h(
      "div",
      { className: "oui-btn-row" },
      h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-snapshot-try": "1", disabled: trial && trial.phase === "loading", onClick: tryIt }, h(Icons.Camera, { size: 16 }), trial && trial.phase === "loading" ? tx("Taking the photo…") : tx("Try: take a photo")),
      camera.snapshot && h("button", { type: "button", className: "oui-btn oui-btn--sm oui-btn--quiet", onClick: () => update((draft) => (draft.camera.snapshot = "")) }, h(Icons.RotateCcw, { size: 16 }), tx("Back to automatic")),
    ),
    trial && trial.phase === "ok" && h("img", { className: "set-snapshot", src: trial.src, alt: tx("The photo taken by the Raspberry"), "data-snapshot-ok": "1" }),
    trial && trial.phase === "ok" && h("div", { className: "set-status set-status--ok" }, h("span", { className: "set-status__dot" }), tx("The Raspberry gets the photo: the AI monitor will see this.")),
    trial && trial.phase === "error" && h("p", { className: "set-field__error", role: "alert", "data-snapshot-error": "1" }, tx("No photo: {error}", { error: trial.text })),
  );
}

/** The main camera (1.59: a page of Settings → Camera, which lists every camera; see 59p-cameras-settings.js). */
function CameraPage() {
  const { settings, update } = useSettings();
  const camera = settings.camera;
  const method = CAMERA_METHODS.find((item) => item.id === camera.method);
  const address = camera.urls[camera.method];
  const isDefault = address === SETTINGS_DEFAULTS.camera.urls[camera.method];
  const pick = (cam) => {
    // 1.201.2: the main camera can only be mirrored and flipped (180° is both); a quarter turn stays with the printer's camera
    if (cam.rotation === 90 || cam.rotation === 270) return toast.notice(tx("Not imported: the main camera cannot be turned by {degrees}°. Choose this camera in the camera card's menu: there it is turned.", { degrees: cam.rotation }), 8000);
    update((draft) => {
      draft.camera.method = cam.method;
      draft.camera.urls[cam.method] = cam.address;
      draft.camera.snapshot = cam.snapshot; // the webcam's own snapshot address ("" = automatic)
      draft.camera.flipH = cam.flipH !== (cam.rotation === 180);
      draft.camera.flipV = cam.flipV !== (cam.rotation === 180);
      if (cam.method === "adaptive" && cam.fps) draft.camera.fps = cam.fps;
    });
    toast.notice(tx("Imported: {name}", { name: cam.name }));
  };
  return h(
    React.Fragment,
    null,
    h(SettingsGroup, { title: tx("Method"), help: ["camera", "method"] }, h(ChoiceRows, { label: tx("Method"), options: CAMERA_METHODS, value: camera.method, onChange: (id) => update((draft) => (draft.camera.method = id)) })),
    h(
      SettingsGroup,
      { title: tx("Address") },
      h(TextSetting, {
        key: camera.method,
        label: method.field,
        value: address,
        validate: cleanCameraAddress,
        error: tx("Write a path that starts with / (like /webcam/webrtc) or a full address http://…"),
        hint: tx("A path on the printer (/webcam/…) or a full address http://…"),
        inputMode: "url",
        onCommit: (value) => update((draft) => (draft.camera.urls[camera.method] = value)),
      }),
      !isDefault && h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm set-inline-btn", onClick: () => update((draft) => (draft.camera.urls[camera.method] = SETTINGS_DEFAULTS.camera.urls[camera.method])) }, h(Icons.RotateCcw, { size: 16 }), tx("Restore the default address")),
    ),
    camera.method === "adaptive" &&
      h(
        SettingsGroup,
        { title: tx("Frames per second"), note: tx("More frames per second = smoother, but more traffic. On a slow network 2–5 are enough.") },
        h(
          "div",
          { className: "set-stepper" },
          h("button", { type: "button", className: "oui-btn", "aria-label": tx("Fewer frames"), disabled: camera.fps <= CAMERA_FPS_MIN, onClick: () => update((draft) => (draft.camera.fps -= 1)) }, "−"),
          h("div", { className: "set-stepper__value" }, camera.fps, h("span", null, " " + tx("photos/s"))),
          h("button", { type: "button", className: "oui-btn", "aria-label": tx("More frames"), disabled: camera.fps >= CAMERA_FPS_MAX, onClick: () => update((draft) => (draft.camera.fps += 1)) }, "+"),
        ),
      ),
    h(
      SettingsGroup,
      { title: tx("Image") },
      h(
        "div",
        { className: "oui-list" },
        h(SwitchRow, { title: tx("Mirror (horizontal)"), detail: tx("Left and right swapped"), checked: camera.flipH, onChange: (value) => update((draft) => (draft.camera.flipH = value)) }),
        h(SwitchRow, { title: tx("Flip (vertical)"), detail: tx("Top and bottom swapped"), checked: camera.flipV, onChange: (value) => update((draft) => (draft.camera.flipV = value)) }),
      ),
    ),
    h(SnapshotSetting, { camera, update }),
    h(PrinterWebcamImport, { onPick: pick }),
  );
}
