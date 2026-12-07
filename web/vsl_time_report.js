import { app } from "../../../scripts/app.js";
import { ComfyWidgets } from "../../../scripts/widgets.js";

// Shows the VSL_TimeReport table inside the node as a read-only text widget.
app.registerExtension({
  name: "vsl.time_report.preview",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== "vsl_time_report") {
      return;
    }

    function populate(text) {
      const value = Array.isArray(text) ? text[0] : text;
      const label = value == null ? "" : String(value);
      if (!this.widgets) {
        this.widgets = [];
      }
      let widget = this.widgets.find((w) => w.name === "report");
      if (!widget) {
        widget = ComfyWidgets.STRING(
          this,
          "report",
          ["STRING", { multiline: true }],
          app
        ).widget;
        widget.inputEl.readOnly = true;
        widget.inputEl.style.opacity = 0.9;
        widget.inputEl.style.fontFamily = "monospace";
        widget.inputEl.style.fontSize = "11px";
        widget.serializeValue = () => undefined;
      }
      widget.value = label;
      requestAnimationFrame(() => {
        const sz = this.computeSize();
        if (sz[0] < this.size[0]) {
          sz[0] = this.size[0];
        }
        if (sz[1] < this.size[1]) {
          sz[1] = this.size[1];
        }
        this.onResize?.(sz);
        app.graph.setDirtyCanvas(true, false);
      });
    }

    const onExecuted = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (message) {
      onExecuted?.apply(this, arguments);
      populate.call(this, message?.text);
    };
  },
});
