# Default Plant Model

The bundled configuration simulates a **pump-fed tank system** with bearing monitoring, alarm logic, and fault injection. It runs out of the box with no configuration needed.

## Connection

| Protocol | Endpoint |
|----------|----------|
| OPC UA | `opc.tcp://localhost:4840/opcua/server/` |
| PLC4X (e.g. Apache NiFi) | `opcua:tcp://localhost:4840/opcua/server?securityPolicy=None` |

Namespace URI: `http://opcua-demo-server.example.com`

## Address Space Tree

```
Objects/
  Plant/
    Machine/
      State              (ns=1;i=2001)  String    — FSM state
    Pump/
      Speed              (ns=1;i=2002)  Double    — Motor speed (rpm)
      Current            (ns=1;i=2003)  Double    — Electrical load (A)
      LinePressure       (ns=1;i=2007)  Double    — Line pressure (kPa)
    Tank/
      Level              (ns=1;i=2006)  Double    — Fill level (%)
      InletFlow          (ns=1;i=2004)  Double    — Flow rate (L/min)
      OutletFlow         (ns=1;i=2005)  Double    — Drain flow (L/min)
    Bearing/
      Temperature        (ns=1;i=2008)  Double    — Bearing temp (C)
      VibrationRMS       (ns=1;i=2009)  Double    — Vibration (mm/s)
    Status/
      QualityFlag        (ns=1;i=2010)  Boolean   — True when healthy
      AlarmCode          (ns=1;i=2011)  UInt32    — Bitfield alarms
```

## Process Graph

The simulation models physical dependencies between variables. Arrows show data flow:

```
Machine State (FSM)
  │
  ├─► pump_speed ──┬──► pump_current
  │                ├──► inlet_flow ────┐
  │                ├──► line_pressure  │
  │                ├──► bearing_temp   │  net flow
  │                └──► vibration_rms  ├──────────► tank_level
  │                                    │
  └─► outlet_flow ─────────────────────┘
```

Root variables (`pump_speed`, `outlet_flow`) are driven by **setpoints** per machine state. All others derive from the process graph through transfer functions.

## Machine State Cycle

The FSM cycles automatically through these states:

```
STOPPED (10s) → STARTING (15s) → RUNNING (300s) → STOPPING (10s) → STOPPED
                                                                        ↑
FAULT (30s) ────────────────────────────────────────────────────────────┘
```

## Steady-State Values (RUNNING)

Approximate values after the system has settled in the RUNNING state:

| Node | Setpoint / Steady-State | Unit |
|------|------------------------|------|
| Speed | 1450 | rpm |
| Current | ~29 | A |
| InletFlow | ~48 | L/min |
| OutletFlow | 35 | L/min |
| LinePressure | ~218 | kPa |
| Temperature | ~54 | C |
| VibrationRMS | ~4.4 | mm/s |
| Level | drifts (net flow ~13 L/min in) | % |

All values include stochastic noise (Ornstein-Uhlenbeck or white Gaussian) and sensor effects (quantization, measurement noise, clamping).

## Alarm Thresholds

| Bit | Code | Condition | Meaning |
|-----|------|-----------|---------|
| 0 | 1 | `bearing_temperature > 80 C` | High bearing temperature |
| 1 | 2 | `vibration_rms > 10 mm/s` | High vibration |
| 2 | 4 | `tank_level < 10%` | Low tank level |
| 3 | 8 | `tank_level > 95%` | High tank level |
| 4 | 16 | Machine in `FAULT` state | Machine fault |

`AlarmCode` is the bitwise OR of all active alarm codes. `QualityFlag` is `true` only when `RUNNING` with `AlarmCode == 0`.

## Fault Scenarios

These faults activate automatically during a run:

| Fault | Target | Type | Activates At | Duration |
|-------|--------|------|-------------|----------|
| `bearing_wear` | VibrationRMS | Growing bias (+0.5/hr) | 600s | 300s |
| `temp_sensor_drift` | Temperature | Growing bias (+1.0/hr) | 900s | 600s |
| `flow_sensor_stuck` | InletFlow | Stuck at 23.5 | 1200s | 60s |
| `pressure_spike` | LinePressure | Random spikes +/-50 kPa (p=0.2%) | 0s | permanent |

## Timing

| Parameter | Value |
|-----------|-------|
| Physics step | 0.1s (10 steps per publish) |
| Publish interval | 1.0s |
