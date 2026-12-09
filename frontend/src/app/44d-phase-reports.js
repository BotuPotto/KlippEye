/* ============================================================================
   44d · PHASE CORRECTION REPORTS (1.179.0)
   What the plugin's verification found, per motor, from the newest verify-*.json in its results folder: the change in
   motor vibration with its interval, all vibration, the weakest speed, and a chart of off and on per speed. The folder is
   read once when the card opens and again when a run ends (never polled). The picture next to a report opens in the photo viewer.
   ========================================================================== */

const PHASE_REPORT_FILE = /^(calibration|verify)-(\d{8}-\d{6})\.json$/;
const PHASE_REPORTS_READ = 4; // the newest verifications read: enough for every motor to have its own
const PHASE_CHART = { height: 190, left: 40, right: 12, top: 10, bottom: 26 };
const PHASE_SPEED_TICKS = [20, 50, 100, 200];

/** A change as the person reads it: -0.843 -> "−84 %" (a real minus sign). */
const phasePercent = (change) => (change > 0.005 ? "+" : change < -0.005 ? "−" : "") + Math.abs(Math.round(change * 100)) + " %";
const phaseSessionDate = (session) => new Date(+session.slice(0, 4), +session.slice(4, 6) - 1, +session.slice(6, 8), +session.slice(9, 11), +session.slice(11, 13)).toLocaleString(LOCALE, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const phaseFileUrl = (root, path, name) => "/server/files/" + [root, ...path.split("/"), name].filter(Boolean).map(encodeURIComponent).join("/");

/** The report files of the results folder, newest first, and the verifications read from the newest ones. `finished` changes when a run ends. */
function usePhaseReports(root, path, finished) {
  const [state, setState] = useState(null); // null: not read yet
  useEffect(() => {
    let live = true;
    (async () => {
      // one folder, not the whole root; a missing folder (404) is «no report yet», any other failure is not
      const response = await fetchFresh("/server/files/directory?path=" + [root, ...path.split("/")].filter(Boolean).map(encodeURIComponent).join("/")).catch(() => null);
      if (!response || (!response.ok && response.status !== 404)) return live && setState({ failed: true, reports: [], verified: [] });
      const listed = response.ok ? ((await response.json().catch(() => ({}))).result || {}).files || [] : [];
      const names = new Set(listed.map((file) => file.filename));
      const reports = [...names]
        .map((name) => ({ name, match: PHASE_REPORT_FILE.exec(name) }))
        .filter((one) => one.match)
        .map((one) => ({ name: one.name, kind: one.match[1], session: one.match[2], picture: names.has(one.name.replace(/\.json$/, ".png")) }))
        .sort((a, b) => (a.session < b.session ? 1 : a.session > b.session ? -1 : 0));
      const verified = await Promise.all(
        reports
          .filter((one) => one.kind === "verify")
          .slice(0, PHASE_REPORTS_READ)
          .map((one) => fetchJson(phaseFileUrl(root, path, one.name)).then((data) => ({ ...one, data }), () => null)),
      );
      if (live) setState({ reports, verified: verified.filter(Boolean) });
    })();
    return () => {
      live = false;
    };
  }, [root, path, finished]);
  return state;
}

/** Off and on per motor speed (log axis); the interval of the change is a band around the «on» line. */
function PhaseChart({ cells, motor }) {
  const [boxRef, width] = useWidth();
  const pad = PHASE_CHART;
  const usable = cells.filter((cell) => cell.off_um > 0 && cell.on_um > 0);
  const plotW = Math.max(1, width - pad.left - pad.right);
  const plotH = pad.height - pad.top - pad.bottom;
  const low = Math.log(usable[0] ? usable[0].speed : 1);
  const span = Math.max(0.01, Math.log(usable.length ? usable[usable.length - 1].speed : 2) - low);
  const x = (speed) => pad.left + ((Math.log(speed) - low) / span) * plotW;
  const top = Math.max(0.01, ...usable.map((cell) => Math.max(cell.off_um, cell.on_um, cell.ci && cell.ci[1] != null ? cell.off_um * (1 + cell.ci[1]) : 0)));
  const y = (um) => pad.top + plotH - (um / top) * plotH;
  const line = (key) => usable.map((cell, i) => (i ? "L" : "M") + x(cell.speed).toFixed(1) + " " + y(cell[key]).toFixed(1)).join("");
  // the interval is of the change on/off - 1, so it is drawn around the «on» line as off * (1 + interval)
  const banded = usable.filter((cell) => cell.ci && cell.ci[0] != null && cell.ci[1] != null);
  const band = banded.length > 1 ? "M" + banded.map((cell) => x(cell.speed).toFixed(1) + " " + y(cell.off_um * (1 + cell.ci[1])).toFixed(1)).join("L") + "L" + banded.slice().reverse().map((cell) => x(cell.speed).toFixed(1) + " " + y(cell.off_um * (1 + cell.ci[0])).toFixed(1)).join("L") + "Z" : "";
  const speedTicks = PHASE_SPEED_TICKS.filter((speed) => usable.length > 1 && speed >= usable[0].speed && speed <= usable[usable.length - 1].speed);
  if (usable.length < 2) return null; // fewer than two points make no line
  const yTicks = [0, 1, 2, 3].map((i) => (top * i) / 3);
  return h(
    "div",
    { className: "phase-chart", "data-phase-chart": motor },
    h(
      "div",
      { className: "phase-chart__plot", ref: boxRef },
      width > 0 &&
        h(
          "svg",
          { className: "phase-chart__svg", width, height: pad.height, role: "img", "aria-label": tx("Vibration of {motor} by speed, correction off and on", { motor: phaseMotorName(motor) }) },
          yTicks.map((value) => h("g", { key: "y" + value }, h("line", { className: "phase-chart__grid", x1: pad.left, x2: width - pad.right, y1: y(value), y2: y(value) }), h("text", { className: "phase-chart__tick", x: pad.left - 6, y: y(value) + 4, textAnchor: "end" }, formatNumber(Number(value.toFixed(1)))))),
          speedTicks.map((speed) => h("text", { key: "x" + speed, className: "phase-chart__tick", x: x(speed), y: pad.height - 6, textAnchor: "middle" }, speed)),
          band && h("path", { className: "phase-chart__band", d: band, "data-phase-band": "1" }),
          h("path", { className: "phase-chart__line is-off", d: line("off_um"), "data-phase-line": "off" }),
          h("path", { className: "phase-chart__line is-on", d: line("on_um"), "data-phase-line": "on" }),
        ),
    ),
    h(
      "div",
      { className: "phase-chart__legend oui-caption" },
      h("span", { className: "phase-chart__key is-off" }, tx("Correction off")),
      h("span", { className: "phase-chart__key is-on" }, tx("Correction on")),
      h("span", null, tx("µm by motor speed (mm/s)")),
    ),
  );
}

/** One motor's newest verification. */
function PhaseMotorReport({ motor, report, status, root, path }) {
  const arm = report.data.by_arm.on[motor];
  const harm = arm.disp_harm;
  const total = harm.total;
  const band = arm.disp_band && arm.disp_band.total;
  const older = status.tables_id && report.data.tables_id && report.data.tables_id[motor] !== status.tables_id[motor];
  const [low, high] = total.ci || [];
  const motorLine = low != null && high != null ? tx("Motor vibration {change} ({low} to {high})", { change: phasePercent(total.change), low: phasePercent(low).replace(" %", ""), high: phasePercent(high).replace(" %", "") }) : tx("Motor vibration {change}", { change: phasePercent(total.change) });
  return h(
    "div",
    { className: "oui-tile phase-report", "data-phase-report": report.name, "data-phase-report-motor": motor },
    h(
      "div",
      { className: "phase-report__head" },
      h("span", { className: "phase-motor__name" }, phaseMotorName(motor)),
      h("span", { className: "oui-caption" }, phaseSessionDate(report.session)),
      older && h("span", { className: "oui-badge oui-badge--warn", "data-phase-older": "1" }, tx("older tables")),
    ),
    h("div", { "data-phase-total": "1" }, motorLine),
    band && band.change != null && h("div", { "data-phase-band-total": "1" }, tx("All vibration {change}", { change: phasePercent(band.change) })),
    harm.worst && h("div", { className: "oui-caption", "data-phase-worst": "1" }, tx("Weakest speed: {speed} mm/s ({change})", { speed: phaseText(harm.worst.speed), change: phasePercent(harm.worst.change) })),
    h(PhaseChart, { cells: harm.cells || [], motor }),
    report.picture && h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-phase-picture": "1", onClick: () => openPhoto(phaseFileUrl(root, path, report.name.replace(/\.json$/, ".png")), phaseMotorName(motor)) }, tx("Open the picture")),
  );
}

function PhaseReports({ status }) {
  const root = status.results_root || "config";
  const path = status.results_path === undefined ? "phase_correction" : status.results_path;
  const state = usePhaseReports(root, path, status.last_run ? String(status.last_run.finished) : "");
  if (!state) return null;
  if (state.failed) return h("div", { className: "oui-well phase-empty", "data-phase-failed": "1" }, tx("The reports could not be read."));
  const motors = Object.keys(status.active || {});
  const newestVerify = state.reports.find((one) => one.kind === "verify");
  const newestCalibration = state.reports.find((one) => one.kind === "calibration");
  // shortcut: the calibration file is never opened, so «estimate» shows its date only; read it when the in-run figure is wanted
  const estimate = newestCalibration && (!newestVerify || newestCalibration.session > newestVerify.session);
  const shown = motors.map((motor) => ({ motor, report: state.verified.find((one) => one.data && one.data.by_arm && one.data.by_arm.on && one.data.by_arm.on[motor]) })).filter((one) => one.report);
  return h(
    "div",
    { className: "phase-reports", "data-phase-reports": "1" },
    !state.reports.length && h("div", { className: "oui-well phase-empty", "data-phase-no-report": "1" }, tx("No report yet")),
    estimate && h("div", { className: "oui-tile", "data-phase-estimate-only": "1" }, tx("Calibration of {date}: estimate, not verified", { date: phaseSessionDate(newestCalibration.session) })),
    shown.map((one) => h(PhaseMotorReport, { key: one.motor, motor: one.motor, report: one.report, status, root, path })),
  );
}
