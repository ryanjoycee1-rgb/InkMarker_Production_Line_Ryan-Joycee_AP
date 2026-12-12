"""Tkinter HMI for the simulated ink marker production line."""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from influx_writer import InfluxTelemetryWriter
from production_line import COMPONENTS, ProductionLine


BG = "#111827"
PANEL = "#1f2937"
PANEL_LIGHT = "#263449"
FG = "#e5e7eb"
MUTED = "#9ca3af"
CYAN = "#38bdf8"
GREEN = "#34d399"
RED = "#fb7185"
AMBER = "#fbbf24"

EVENT_STAGE = "stage"
EVENT_DEFECT = "defect"
EVENT_COMPLETE = "complete"
EVENT_STATUS = "status"
EVENT_DATABASE = "database"
EVENT_STOPPED = "stopped"
EVENT_FAULT = "fault"

STEPS = [*COMPONENTS, ("inspection", "Final inspection"), ("shipping", "Pack and ship")]
STEP_DELAY = 0.35


class MarkerLineHMI(tk.Tk):
    """Operator panel; the simulation runs off the Tk UI thread."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Ink Marker Production Line | HMI")
        self.configure(bg=BG)
        self.geometry("980x700")
        self.minsize(860, 620)

        self._events: queue.Queue[dict] = queue.Queue()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._line = ProductionLine()
        self._running = False
        self._close_requested = False
        self._active_step: str | None = None
        self._reported_defects = 0
        self._step_cards: dict[str, tk.Frame] = {}

        self._total_var = tk.StringVar(value="0")
        self._shipped_var = tk.StringVar(value="0")
        self._rejected_var = tk.StringVar(value="0")
        self._defects_var = tk.StringVar(value="0")
        self._machine_var = tk.StringVar(value="STOPPED")
        self._stage_var = tk.StringVar(value="Idle")
        self._database_var = tk.StringVar(value="Not connected")
        self._fault_var = tk.StringVar(value="No active machine fault")
        self._fault_detail_var = tk.StringVar(value="")

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._request_close)
        self.after(80, self._poll_events)

    def _build_ui(self) -> None:
        header = tk.Frame(self, bg="#0b1220", padx=24, pady=18)
        header.pack(fill="x")
        tk.Label(
            header,
            text="INK MARKER PRODUCTION LINE",
            bg="#0b1220", fg=CYAN,
            font=("Segoe UI", 18, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header,
            text="Four component stations, final inspection, and shipping",
            bg="#0b1220", fg=MUTED,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(4, 0))

        controls = tk.Frame(self, bg=BG, padx=20, pady=14)
        controls.pack(fill="x")
        self._button(controls, "START", GREEN, self._start).pack(side="left", padx=(0, 8))
        self._stop_button = self._button(controls, "STOP", RED, self._stop, state="disabled")
        self._stop_button.pack(side="left", padx=8)
        self._reset_button = self._button(controls, "RESET", AMBER, self._reset)
        self._reset_button.pack(side="left", padx=8)

        state_panel = tk.Frame(controls, bg=PANEL, padx=14, pady=9)
        state_panel.pack(side="right")
        tk.Label(state_panel, text="MACHINE", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tk.Label(state_panel, textvariable=self._machine_var, bg=PANEL, fg=AMBER,
                 font=("Segoe UI", 12, "bold")).pack(anchor="w")

        metrics = tk.Frame(self, bg=BG, padx=16)
        metrics.pack(fill="x")
        self._metric(metrics, "Markers inspected", self._total_var, CYAN, 0)
        self._metric(metrics, "Shipped markers", self._shipped_var, GREEN, 1)
        self._metric(metrics, "Rejected markers", self._rejected_var, RED, 2)
        self._metric(metrics, "Defects found", self._defects_var, AMBER, 3)

        line_panel = tk.Frame(self, bg=PANEL, padx=18, pady=14)
        line_panel.pack(fill="x", padx=20, pady=(16, 10))
        tk.Label(line_panel, text="PRODUCTION FLOW", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 12))
        flow = tk.Frame(line_panel, bg=PANEL)
        flow.pack(fill="x")
        for index, (key, label) in enumerate(STEPS):
            card = tk.Frame(flow, bg=PANEL_LIGHT, padx=12, pady=14,
                            highlightthickness=1, highlightbackground="#374151")
            card.pack(side="left", fill="both", expand=True)
            self._step_cards[key] = card
            tk.Label(card, text=f"{index + 1:02d}", bg=PANEL_LIGHT, fg=CYAN,
                     font=("Segoe UI", 9, "bold")).pack(anchor="w")
            tk.Label(card, text=label, bg=PANEL_LIGHT, fg=FG,
                     font=("Segoe UI", 10, "bold"), wraplength=130,
                     justify="left").pack(anchor="w", pady=(5, 0))
            if index < len(STEPS) - 1:
                tk.Label(flow, text="›", bg=PANEL, fg=MUTED,
                         font=("Segoe UI", 20)).pack(side="left", padx=7)
        status = tk.Frame(line_panel, bg=PANEL)
        status.pack(fill="x", pady=(12, 0))
        tk.Label(status, text="Current stage:", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(side="left")
        tk.Label(status, textvariable=self._stage_var, bg=PANEL, fg=CYAN,
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(6, 0))

        fault_panel = tk.Frame(self, bg="#2b1d24", padx=16, pady=10)
        fault_panel.pack(fill="x", padx=20, pady=(0, 10))
        tk.Label(fault_panel, text="MACHINE FAULT", bg="#2b1d24", fg=RED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tk.Label(fault_panel, text="Reason:", bg="#2b1d24", fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(3, 0))
        tk.Label(fault_panel, textvariable=self._fault_var, bg="#2b1d24", fg=FG,
                 font=("Segoe UI", 9), wraplength=900, justify="left").pack(anchor="w")
        tk.Label(fault_panel, text="Technical detail:", bg="#2b1d24", fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(5, 0))
        tk.Label(fault_panel, textvariable=self._fault_detail_var, bg="#2b1d24", fg=FG,
                 font=("Segoe UI", 9), wraplength=900, justify="left").pack(anchor="w")

        log_panel = tk.Frame(self, bg=PANEL, padx=16, pady=12)
        log_panel.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        tk.Label(log_panel, text="DEFECT / REJECTION LOG", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 8))
        columns = ("time", "marker", "station", "reason")
        self._defect_log = ttk.Treeview(log_panel, columns=columns,
                                        show="headings", height=8)
        for col, title, width in (
            ("time", "Time", 90),
            ("marker", "Marker", 100),
            ("station", "Station", 180),
            ("reason", "Defect reason", 480),
        ):
            self._defect_log.heading(col, text=title)
            self._defect_log.column(col, width=width,
                                    anchor="w", stretch=(col == "reason"))
        self._defect_log.pack(fill="both", expand=True)

        footer = tk.Frame(self, bg=BG, padx=22, pady=8)
        footer.pack(fill="x")
        tk.Label(footer, text="InfluxDB:", bg=BG, fg=MUTED,
                 font=("Segoe UI", 9)).pack(side="left")
        tk.Label(footer, textvariable=self._database_var, bg=BG, fg=MUTED,
                 font=("Segoe UI", 9)).pack(side="left", padx=(5, 0))

    @staticmethod
    def _button(parent: tk.Widget, text: str, color: str, command,
                state: str = "normal") -> tk.Button:
        return tk.Button(
            parent, text=text, command=command, state=state,
            bg=color, fg="#111827", activebackground=color,
            disabledforeground="#64748b", relief="flat", bd=0,
            padx=18, pady=9, cursor="hand2",
            font=("Segoe UI", 10, "bold"),
        )

    @staticmethod
    def _metric(parent: tk.Widget, title: str, value: tk.StringVar,
                color: str, column: int) -> None:
        tile = tk.Frame(parent, bg=PANEL, padx=14, pady=12)
        tile.grid(row=0, column=column, sticky="nsew", padx=4)
        parent.grid_columnconfigure(column, weight=1)
        tk.Label(tile, text=title.upper(), bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tk.Label(tile, textvariable=value, bg=PANEL, fg=color,
                 font=("Segoe UI", 22, "bold")).pack(anchor="w", pady=(4, 0))

    def _start(self) -> None:
        if self._running:
            return
        self._stop_event.clear()
        self._running = True
        self._machine_var.set("RUNNING")
        self._fault_var.set("No active machine fault")
        self._fault_detail_var.set("")
        self._stage_var.set("Starting...")
        self._stop_button.configure(state="normal")
        self._reset_button.configure(state="disabled")
        self._set_active_step(None)
        self._thread = threading.Thread(target=self._production_worker,
                                        name="marker-line-worker", daemon=True)
        self._thread.start()

    def _stop(self) -> None:
        if self._running:
            self._stop_event.set()
            self._machine_var.set("STOPPING")
            self._stop_button.configure(state="disabled")
            self._stage_var.set("Finishing the current marker before stopping...")

    def _reset(self) -> None:
        if self._running:
            return
        self._line.reset()
        self._reported_defects = 0
        self._total_var.set("0")
        self._shipped_var.set("0")
        self._rejected_var.set("0")
        self._defects_var.set("0")
        self._stage_var.set("Idle")
        self._machine_var.set("STOPPED")
        self._fault_var.set("No active machine fault")
        self._fault_detail_var.set("")
        self._defect_log.delete(*self._defect_log.get_children())
        self._set_active_step(None)

    def _production_worker(self) -> None:
        state = "RUNNING"
        current_stage = "Starting"
        last_defect = ""

        def report_database(status: str, message: str) -> None:
            self._events.put({"type": EVENT_DATABASE, "status": status,
                              "message": message})

        writer = InfluxTelemetryWriter(report_status=report_database)
        try:
            writer.connect()
            writer.write_snapshot(self._line.snapshot(state, current_stage, last_defect))
            self._events.put({"type": EVENT_STATUS, "state": state,
                              "stage": current_stage})

            def emit(event: dict) -> None:
                nonlocal current_stage, last_defect
                self._events.put(event)
                if event["type"] == EVENT_STAGE:
                    current_stage = event["label"]
                elif event["type"] == EVENT_DEFECT:
                    last_defect = event["reason"]
                elif event["type"] == EVENT_COMPLETE:
                    current_stage = "Idle"
                writer.write_snapshot(
                    self._line.snapshot(state, current_stage, last_defect)
                )

            while not self._stop_event.is_set():
                result = self._line.produce_one(self._stop_event, emit,
                                                step_delay=STEP_DELAY)
                if result is None:
                    break

            state = "STOPPED"
            current_stage = "Idle"
            writer.write_snapshot(self._line.snapshot(state, current_stage, last_defect))
            self._events.put({"type": EVENT_STOPPED})
        except Exception as exc:
            state = "FAULTED"
            self._events.put({
                "type": EVENT_FAULT,
                "reason": (
                    f"An unexpected error occurred during {current_stage.lower()}. "
                    "The line stopped to prevent further production."
                ),
                "details": f"{type(exc).__name__}: {exc}",
            })
            writer.write_snapshot(self._line.snapshot(state, current_stage, last_defect))
            self._events.put({"type": EVENT_STOPPED, "faulted": True})
        finally:
            writer.close()

    def _set_active_step(self, active_key: str | None) -> None:
        self._active_step = active_key
        for key, card in self._step_cards.items():
            active = key == active_key
            card.configure(bg="#12364a" if active else PANEL_LIGHT,
                           highlightbackground=CYAN if active else "#374151")
            for child in card.winfo_children():
                child.configure(bg="#12364a" if active else PANEL_LIGHT)

    def _poll_events(self) -> None:
        try:
            while True:
                event = self._events.get_nowait()
                kind = event.get("type")
                if kind == EVENT_STAGE:
                    self._stage_var.set(f"{event['label']} — marker #{event['marker']}")
                    self._set_active_step(event["key"])
                elif kind == EVENT_DEFECT:
                    self._reported_defects += 1
                    self._defects_var.set(str(self._reported_defects))
                    self._defect_log.insert(
                        "", "end",
                        values=(time.strftime("%H:%M:%S"),
                                f"#{event['marker']}",
                                event["station"], event["reason"]),
                    )
                    self._trim_log()
                elif kind == EVENT_COMPLETE:
                    self._total_var.set(str(event["markers_total"]))
                    self._shipped_var.set(str(event["markers_shipped"]))
                    self._rejected_var.set(str(event["markers_rejected"]))
                    self._reported_defects = event["defects_total"]
                    self._defects_var.set(str(self._reported_defects))
                    self._stage_var.set(
                        f"Marker #{event['marker']} {event['outcome'].lower()}"
                    )
                    self._set_active_step(None)
                elif kind == EVENT_STATUS:
                    self._machine_var.set(event["state"])
                elif kind == EVENT_DATABASE:
                    self._database_var.set(event["message"])
                elif kind == EVENT_FAULT:
                    self._machine_var.set("FAULTED")
                    self._fault_var.set(event["reason"])
                    self._fault_detail_var.set(event["details"])
                    self._stage_var.set("Fault — press Reset after the line stops")
                    self._set_active_step(None)
                elif kind == EVENT_STOPPED:
                    self._running = False
                    self._stop_button.configure(state="disabled")
                    self._reset_button.configure(state="normal")
                    if not event.get("faulted") and self._machine_var.get() != "FAULTED":
                        self._machine_var.set("STOPPED")
                        self._stage_var.set("Idle")
                        self._set_active_step(None)
        except queue.Empty:
            pass

        if self._close_requested and (self._thread is None or not self._thread.is_alive()):
            self.destroy()
            return
        self.after(80, self._poll_events)

    def _trim_log(self) -> None:
        rows = self._defect_log.get_children()
        for old_row in rows[:-100]:
            self._defect_log.delete(old_row)
        self._defect_log.yview_moveto(1.0)

    def _request_close(self) -> None:
        if self._running:
            self._close_requested = True
            self._stop_event.set()
            self._stop_button.configure(state="disabled")
        else:
            self.destroy()


if __name__ == "__main__":
    MarkerLineHMI().mainloop()



