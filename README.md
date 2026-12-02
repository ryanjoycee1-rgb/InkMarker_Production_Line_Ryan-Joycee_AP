# Ink Marker Production Line

A local Python simulation of an ink marker assembly line. It models four component stations (body, ink cartridge, tip/nib, and cap), followed by final inspection and packing/shipping.

The Tkinter HMI provides Start, Stop, and Reset controls, live inspected/shipped/rejected counts, a defect log with reasons, machine status, and an InfluxDB connection status. Component and final-inspection defects are simulated, so production totals vary between runs.

`influx_writer.py` contains the telemetry writer used by the HMI. The Docker Compose stack and Grafana dashboard configuration will be added in a later project step.
