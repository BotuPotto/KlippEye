/* ============================================================================
   53 · AI RESULT VIEWS
   Turns what the AI answers into cards:
     · <LogAnalysis>   – markdown about the system logs, shown as a report,
     · <PrintAnalysis> – the verdict on a running print (the problem, how likely
                         it is, what the AI saw and the suggested action).
   ========================================================================== */

/** The AI's answer about the system logs, as a report (see 53-ai-markdown.js). */
function LogAnalysis({ text }) {
  if (!text) return h("div", { className: "oui-caption" }, tx("No content"));
  return h(AiReport, { key: text, text });
}

/* ---------------------------------------------------------------------------
   Print analysis
   ------------------------------------------------------------------------- */
/**
 * The AI's advice as "CONTINUE" | "PAUSE" | "CANCEL" ("" when there is none).
 */
function aiAction(value) {
  const text = String(value || "").toUpperCase();
  if (text.includes("CANCEL")) return "CANCEL";
  if (text.includes("PAUS")) return "PAUSE";
  return text.trim() ? "CONTINUE" : "";
}
const AI_ACTION_LABELS = { CONTINUE: txc("verdict", "CONTINUE"), PAUSE: txc("verdict", "PAUSE"), CANCEL: txc("verdict", "CANCEL") };
const aiActionLabel = (value) => AI_ACTION_LABELS[aiAction(value)] || "";
const ACTION_TONES = { CANCEL: "danger", PAUSE: "warn", CONTINUE: "ok" };
const actionTone = (action) => ACTION_TONES[aiAction(action)] || "ok";

const StatusDot = ({ alert }) => h("span", { className: cx("oui-dot", alert ? "ai-dot--alert" : "ai-dot--ok") });

/** The verdict on the running print: which problem, how likely it is and what the AI saw. */
function PrintAnalysis({ verdict }) {
  const defect = AI_DEFECTS.find((one) => isPlainObject(verdict[one.id]) && verdict[one.id].detected);
  const percent = Number.isFinite(verdict.failing) ? verdict.failing : defect && verdict[defect.id].confidence;
  return h(
    "div",
    { className: "ai-print", "data-defect": defect ? defect.id : "" },
    h(
      "div",
      { className: "flex items-center justify-between gap-2" },
      h("div", { className: "flex items-center gap-2" }, h(StatusDot, { alert: Boolean(defect) }), h("span", { className: "oui-label" }, defect ? defect.title : tx("No problem seen"))),
      h("span", { className: "oui-badge oui-badge--" + actionTone(verdict.action) }, aiActionLabel(verdict.action)),
    ),
    h("div", { className: "ai-summary" }, h("div", { className: "ai-summary__text" }, verdict.summary || tx("No summary"))),
    Number.isFinite(percent) && h("div", { className: "oui-caption" }, tx("How likely a failure is: {percent}%", { percent })),
  );
}
