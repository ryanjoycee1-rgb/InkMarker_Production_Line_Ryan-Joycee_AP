"""Small InfluxDB 2.x writer for marker-line telemetry."""

from __future__ import annotations

from datetime import datetime, timezone
import os
from typing import Callable


class InfluxTelemetryWriter:
    """Write line snapshots to InfluxDB; report errors without stopping the line."""

    def __init__(self, report_status: Callable[[str, str], None] | None = None):
        self.url = os.getenv("INFLUXDB_URL", "http://localhost:8086")
        self.token = os.getenv("INFLUXDB_TOKEN", "marker-demo-token-change-before-sharing")
        self.org = os.getenv("INFLUXDB_ORG", "lecture")
        self.bucket = os.getenv("INFLUXDB_BUCKET", "marker_line")
        self._report_status = report_status or (lambda _status, _message: None)
        self._client = None
        self._write_api = None
        self._disabled = False

    def connect(self) -> bool:
        try:
            from influxdb_client import InfluxDBClient
            from influxdb_client.client.write_api import SYNCHRONOUS

            self._client = InfluxDBClient(url=self.url, token=self.token, org=self.org, timeout=2500)
            if not self._client.ping():
                raise ConnectionError("InfluxDB did not respond to its health check")
            self._write_api = self._client.write_api(write_options=SYNCHRONOUS)
            self._report_status("connected", f"Connected to InfluxDB at {self.url}")
            return True
        except Exception as exc:
            self._disabled = True
            self._report_status("disconnected", f"InfluxDB unavailable: {exc}")
            return False

    def write_snapshot(self, snapshot: dict) -> None:
        if self._disabled or self._write_api is None:
            return
        try:
            from influxdb_client import Point

            point = Point("marker_line")
            point.tag("line", os.getenv("PRODUCTION_LINE", "A"))
            point.field("state", str(snapshot.get("state", "STOPPED")))
            point.field("stage", str(snapshot.get("stage", "Idle")))
            point.field("markers_total", int(snapshot.get("markers_total", 0)))
            point.field("markers_shipped", int(snapshot.get("markers_shipped", 0)))
            point.field("markers_rejected", int(snapshot.get("markers_rejected", 0)))
            point.field("defects_total", int(snapshot.get("defects_total", 0)))
            point.field("last_defect", str(snapshot.get("last_defect", "None")) or "None")
            point.time(datetime.now(timezone.utc))
            self._write_api.write(bucket=self.bucket, org=self.org, record=point)
        except Exception as exc:
            self._disabled = True
            self._report_status("disconnected", f"InfluxDB write failed; simulation continues: {exc}")

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

