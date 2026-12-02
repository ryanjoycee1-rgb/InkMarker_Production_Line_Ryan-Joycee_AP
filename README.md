# Ink Marker Production Line

A local Python simulation of an ink marker assembly line. It models four component stations (body, ink cartridge, tip/nib, and cap), followed by final inspection and packing/shipping.

The Tkinter HMI provides Start, Stop, and Reset controls, live inspected/shipped/rejected counts, a defect log with reasons, machine status, and an InfluxDB connection status. Component and final-inspection defects are simulated, so production totals vary between runs.

## Start the local services

1. Start Docker Desktop and wait for Docker Engine to be ready.
2. In a PowerShell terminal opened in this folder, create and activate a Python environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

3. Run `docker compose up -d` to start InfluxDB and Grafana and provision the datasource and dashboard.
4. Run `python hmi.py` to start the simulation.
5. Open Grafana at `http://localhost:3001`. The local admin credentials are in the ignored `.env` file. InfluxDB is available at `http://localhost:8087`.

The HMI writes machine state and inspected, shipped, rejected, and defect counts to the `marker_line` bucket. Grafana connects to InfluxDB inside the Compose network; the HMI connects through the local host port.

The Compose services bind to the local computer only and use separate Docker volumes for this project. The local `.env` file is excluded from Git; do not commit it or publish its credentials. The provided `.env.example` is a template for rebuilding the local configuration.

Use `docker compose down` to stop the services. Their data volumes remain in place.
