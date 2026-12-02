"""Simulation logic for a four-stage ink marker production line."""

from __future__ import annotations

import random
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable


COMPONENTS = (
    ("body", "Marker body"),
    ("ink_cartridge", "Ink cartridge"),
    ("tip", "Tip / nib"),
    ("cap", "Cap"),
)

DEFAULT_DEFECT_RATES = {
    "body": 0.025,
    "ink_cartridge": 0.025,
    "tip": 0.025,
    "cap": 0.025,
    "assembly": 0.015,
}
DEFECT_REASONS = {
    "body": "Body cracked or misshapen",
    "ink_cartridge": "Ink cartridge missing or leaking",
    "tip": "Tip blocked or misaligned",
    "cap": "Cap fit out of tolerance",
    "assembly": "Final fit check failed",
}

EventCallback = Callable[[dict], None]


@dataclass
class Marker:
    """One marker moving through the simulated line."""

    serial: int
    defects: list[str] = field(default_factory=list)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class ProductionLine:
    """Runs one marker at a time and records shipped and rejected products."""

    def __init__(self, defect_rates: dict[str, float] | None = None):
        self.defect_rates = {**DEFAULT_DEFECT_RATES, **(defect_rates or {})}
        for station, rate in self.defect_rates.items():
            if not 0 <= rate <= 1:
                raise ValueError(f"Defect rate for {station} must be between 0 and 1")
        self._random = random.Random()
        self.next_serial = 1
        self.markers_total = 0
        self.markers_shipped = 0
        self.markers_rejected = 0
        self.defects_total = 0

    def reset(self) -> None:
        """Clear counters and start numbering markers from one again."""
        self.next_serial = 1
        self.markers_total = 0
        self.markers_shipped = 0
        self.markers_rejected = 0
        self.defects_total = 0

    def snapshot(self, state: str, stage: str = "Idle", last_defect: str = "") -> dict:
        return {
            "state": state,
            "stage": stage,
            "markers_total": self.markers_total,
            "markers_shipped": self.markers_shipped,
            "markers_rejected": self.markers_rejected,
            "defects_total": self.defects_total,
            "last_defect": last_defect,
        }

    def produce_one(
        self,
        stop_event: threading.Event,
        emit: EventCallback,
        step_delay: float = 0.35,
    ) -> dict | None:
        """Simulate one marker through assembly, inspection, and shipping.

        Return None if Stop interrupts an unfinished marker. Products with one
        or more detected defects are rejected with explicit reason strings.
        Passing products go through shipping before their shipped count rises.
        """
        marker = Marker(serial=self.next_serial)
        self.next_serial += 1

        for key, label in COMPONENTS:
            if stop_event.is_set():
                return None
            emit({"type": "stage", "key": key, "label": label, "marker": marker.serial})
            if stop_event.wait(step_delay):
                return None

            if self._random.random() < self.defect_rates[key]:
                reason = DEFECT_REASONS[key]
                marker.defects.append(reason)
                emit({
                    "type": "defect",
                    "marker": marker.serial,
                    "station": label,
                    "reason": reason,
                })

        if stop_event.is_set():
            return None
        emit({"type": "stage", "key": "inspection", "label": "Final inspection", "marker": marker.serial})
        if stop_event.wait(step_delay):
            return None

        if self._random.random() < self.defect_rates["assembly"]:
            reason = DEFECT_REASONS["assembly"]
            marker.defects.append(reason)
            emit({
                "type": "defect",
                "marker": marker.serial,
                "station": "Final inspection",
                "reason": reason,
            })

        self.markers_total += 1
        self.defects_total += len(marker.defects)
        if marker.defects:
            self.markers_rejected += 1
            outcome = "REJECTED"
        else:
            emit({"type": "stage", "key": "shipping", "label": "Pack and ship", "marker": marker.serial})
            # Finish this operation if Stop is pressed mid-shipment: it is safer
            # to complete the product's current operation before stopping.
            stop_event.wait(step_delay)
            self.markers_shipped += 1
            outcome = "SHIPPED"

        result = {
            "type": "complete",
            "marker": marker.serial,
            "outcome": outcome,
            "reasons": list(marker.defects),
            "markers_total": self.markers_total,
            "markers_shipped": self.markers_shipped,
            "markers_rejected": self.markers_rejected,
            "defects_total": self.defects_total,
        }
        emit(result)
        return result
