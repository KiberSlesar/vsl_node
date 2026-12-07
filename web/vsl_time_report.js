import { app } from "../../../scripts/app.js";
import { api } from "../../../scripts/api.js";
import { ComfyWidgets } from "../../../scripts/widgets.js";

// Shows the VSL_TimeReport table inside the node as a read-only text widget.
// The table is cleared when a run starts and filled again when it finishes, so
// the node always reflects the current prompt — even if it executed early.

function reportWidget(node) {
  if (!node.widgets) {
    node.widgets = [];
  }
  let widget = node.widgets.find((w) => w.name === "report");
  if (!widget) {
    widget = ComfyWidgets.STRING(node, "report", ["STRING", { multiline: true }], app).widget;
    widget.inputEl.readOnly = true;
    widget.inputEl.style.opacity = 0.9;
    widget.inputEl.style.fontFamily = "monospace";
    widget.inputEl.style.fontSize = "11px";
    widget.serializeValue = () => undefined;
  }
  return widget;
}

function populate(node, text) {
  const value = Array.isArray(text) ? text[0] : text;
  const label = value == null ? "" : String(value);
  const widget = reportWidget(node);
  widget.value = label;
  requestAnimationFrame(() => {
    const sz = node.computeSize();
    if (sz[0] < node.size[0]) {
      sz[0] = node.size[0];
    }
    if (sz[1] < node.size[1]) {
      sz[1] = node.size[1];
    }
    node.onResize?.(sz);
    app.graph.setDirtyCanvas(true, false);
  });
}

function formatTable(rows, minSeconds, topN) {
  if (!rows || !rows.length) {
    return "(no timings yet for this run)";
  }
  const hidden = rows.filter((r) => r.seconds < minSeconds).length;
  let visible = rows.filter((r) => r.seconds >= minSeconds).sort((a, b) => b.seconds - a.seconds);
  if (topN > 0) {
    visible = visible.slice(0, topN);
  }
  if (!visible.length) {
    return `(nothing took ${minSeconds}s or more; ${hidden} node(s) were faster)`;
  }
  const lines = ["  seconds  cached  node        class"];
  let total = 0;
  for (const r of visible) {
    total += r.seconds;
    const id = r.node + (r.subgraph ? " (sub)" : "");
    lines.push(
      `${r.seconds.toFixed(3).padStart(9)}  ${(r.cached ? "yes" : "no").padEnd(6)}  ${id.padEnd(10)}  ${r.class}`
    );
  }
  lines.push(`${"---".padStart(9)}`);
  lines.push(`${total.toFixed(3).padStart(9)}  total for ${visible.length} node(s)`);
  if (hidden) {
    lines.push(`(${hidden} node(s) under ${minSeconds}s hidden)`);
  }
  return lines.join("\n");
}

function reportNodes() {
  return (app.graph?._nodes || []).filter((n) => n.type === "vsl_time_report");
}

function widgetValue(node, name, fallback) {
  const w = node.widgets?.find((x) => x.name === name);
  const v = w ? Number(w.value) : NaN;
  return Number.isFinite(v) ? v : fallback;
}

app.registerExtension({
  name: "vsl.time_report.preview",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== "vsl_time_report") {
      return;
    }
    const onExecuted = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (message) {
      onExecuted?.apply(this, arguments);
      populate(this, message?.text);
    };
  },
});

// A new run starts from a blank table, so stale numbers never sit on the canvas.
api.addEventListener("execution_start", () => {
  for (const node of reportNodes()) {
    reportWidget(node).value = "";
  }
  app.graph?.setDirtyCanvas(true, false);
});

// The backend pushes the finished run: fill every report node with it, each one
// filtered by its own min_seconds / top_n.
api.addEventListener("vsl.time_report", (event) => {
  const rows = event?.detail?.rows || [];
  for (const node of reportNodes()) {
    const minSeconds = widgetValue(node, "min_seconds", 1.0);
    const topN = widgetValue(node, "top_n", 0);
    populate(node, formatTable(rows, minSeconds, topN));
  }
});
