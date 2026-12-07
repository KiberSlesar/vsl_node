"""vsl_time_report — per-node execution timing for the whole prompt.

The profiler is installed once at import: it wraps ``execution.execute`` so
every executed node is timed, including nodes inside subgraphs (their ids
arrive flattened as ``10:4`` or as runtime ephemeral ids that map back through
``DynamicPrompt.get_real_node_id`` / ``get_display_node_id``).

When a prompt finishes the table is printed to the ComfyUI console and the full
run is written to ``output/node_times.json`` (every row, no threshold). The
``VSL_TimeReport`` node shows the table inside the node itself via its text
widget; ``min_seconds`` (default 1.0) hides the fast nodes from that table.
"""
from __future__ import annotations

import functools
import json
import os
import time

try:
    import folder_paths
except Exception:  # pragma: no cover - ComfyUI always provides it
    folder_paths = None

# Nodes faster than this are left out of the printed table (the JSON keeps every row).
DEFAULT_MIN_SECONDS = 1.0

_RUNS: dict[str, list[dict]] = {}
_LAST: dict = {"prompt_id": None, "rows": []}
_CURRENT: dict = {"prompt_id": None}


def _record(prompt_id, node_id, class_type, seconds, cached, real_id=None, display_id=None):
    real_id = str(real_id) if real_id is not None else str(node_id)
    display_id = str(display_id) if display_id is not None else str(node_id)
    uid = str(node_id)
    in_subgraph = (":" in uid) or (real_id != uid) or (display_id != uid)
    _RUNS.setdefault(str(prompt_id), []).append({
        "node": uid,
        "class": class_type,
        "seconds": round(seconds, 4),
        "cached": bool(cached),
        "subgraph": in_subgraph,
        "real": real_id if real_id != uid else None,
    })


def _table(rows, top_n=0, min_seconds=DEFAULT_MIN_SECONDS):
    if not rows:
        return "(no timings yet for this run)"
    hidden = [r for r in rows if r["seconds"] < min_seconds]
    visible = [r for r in rows if r["seconds"] >= min_seconds]
    if not visible:
        return f"(nothing took {min_seconds:g}s or more; {len(hidden)} node(s) were faster)"
    ordered = sorted(visible, key=lambda r: r["seconds"], reverse=True)
    if top_n and top_n > 0:
        ordered = ordered[:top_n]
    lines = [f"{'seconds':>9}  {'cached':<6}  {'node':<10}  class"]
    total = 0.0
    for r in ordered:
        total += r["seconds"]
        nid = r["node"] + (" (sub)" if r.get("subgraph") else "")
        lines.append(f"{r['seconds']:>9.3f}  {'yes' if r['cached'] else 'no':<6}  {nid:<10}  {r['class']}")
    lines.append(f"{'---':>9}")
    lines.append(f"{total:>9.3f}  total for {len(ordered)} node(s)")
    if hidden:
        lines.append(f"({len(hidden)} node(s) under {min_seconds:g}s hidden)")
    return "\n".join(lines)


def _finish(prompt_id):
    rows = _RUNS.get(str(prompt_id)) or []
    if not rows:
        return
    table = _table(rows)
    print("\n[VSL TimeReport] per-node execution time\n" + table + "\n", flush=True)
    _LAST["prompt_id"] = str(prompt_id)
    _LAST["rows"] = list(rows)
    try:
        from server import PromptServer
        # Push the finished run to the open canvases: the node shows the final table
        # even when it executed before the rest of the graph.
        PromptServer.instance.send_sync("vsl.time_report", {"prompt_id": str(prompt_id), "rows": rows})
    except Exception as e:
        print(f"[VSL TimeReport] could not push the report: {e}", flush=True)
    try:
        out_dir = folder_paths.get_output_directory() if folder_paths else os.getcwd()
        with open(os.path.join(out_dir, "node_times.json"), "w", encoding="utf-8") as f:
            json.dump({"prompt_id": str(prompt_id), "rows": rows}, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[VSL TimeReport] could not write node_times.json: {e}", flush=True)


def _install_execute_patch():
    import execution

    orig = execution.execute
    if getattr(orig, "_vsl_time_report", False):
        return

    @functools.wraps(orig)
    async def timed(*args, **kwargs):
        dynprompt = args[1] if len(args) > 1 else kwargs.get("dynprompt")
        caches = args[2] if len(args) > 2 else kwargs.get("caches")
        current_item = args[3] if len(args) > 3 else kwargs.get("current_item")
        prompt_id = args[6] if len(args) > 6 else kwargs.get("prompt_id")
        class_type = "?"
        try:
            class_type = dynprompt.get_node(current_item)["class_type"]
        except Exception:
            pass
        real_id = display_id = current_item
        try:
            real_id = dynprompt.get_real_node_id(current_item)
        except Exception:
            pass
        try:
            display_id = dynprompt.get_display_node_id(current_item)
        except Exception:
            pass
        cached = False
        try:
            cached = (await caches.outputs.get(current_item)) is not None
        except Exception:
            pass
        t0 = time.perf_counter()
        try:
            return await orig(*args, **kwargs)
        finally:
            _record(prompt_id, current_item, class_type, time.perf_counter() - t0, cached, real_id, display_id)

    timed._vsl_time_report = True
    execution.execute = timed


def _install_prompt_patch():
    import execution

    orig = execution.PromptExecutor.execute
    if getattr(orig, "_vsl_time_report", False):
        return

    @functools.wraps(orig)
    def wrapped(self, prompt, prompt_id, extra_data={}, execute_outputs=[]):
        # A new prompt starts with a clean slate: no rows from earlier runs survive it.
        _CURRENT["prompt_id"] = str(prompt_id)
        _RUNS[str(prompt_id)] = []
        try:
            return orig(self, prompt, prompt_id, extra_data, execute_outputs)
        finally:
            _finish(prompt_id)

    wrapped._vsl_time_report = True
    execution.PromptExecutor.execute = wrapped


try:
    _install_execute_patch()
    _install_prompt_patch()
except Exception as e:  # a profiler must never break ComfyUI
    print(f"[VSL TimeReport] patch failed: {e}", flush=True)


class VSLTimeReport:
    """Show per-node execution times, in the node and in the console."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "min_seconds": ("FLOAT", {"default": DEFAULT_MIN_SECONDS, "min": 0.0, "max": 3600.0, "step": 0.1,
                                          "tooltip": "Hide nodes faster than this"}),
                "top_n": ("INT", {"default": 0, "min": 0, "max": 500, "tooltip": "0 = every node above the threshold"}),
                "show_last_run": ("BOOLEAN", {"default": False, "tooltip": "Report the previous finished prompt instead of the current one"}),
            },
            # Wire anything here to force this node to run after it (the value is ignored).
            "optional": {"after": ("*",)},
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("report",)
    FUNCTION = "report"
    CATEGORY = "VSL"
    OUTPUT_NODE = True

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def report(self, min_seconds=DEFAULT_MIN_SECONDS, top_n=0, show_last_run=False, **kwargs):
        # Only this run's rows: nothing from earlier prompts leaks in, so a node that
        # runs before the others reports an empty table instead of stale numbers.
        if show_last_run:
            rows = _LAST["rows"]
        else:
            rows = _RUNS.get(_CURRENT.get("prompt_id") or "") or []
        table = _table(rows, top_n, min_seconds)
        print("\n[VSL TimeReport] report\n" + table + "\n", flush=True)
        return {"ui": {"text": [table]}, "result": (table,)}
