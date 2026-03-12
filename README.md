# OPC-UA Demo Server

A YAML-configured OPC-UA server with a **layered industrial signal simulator**. Instead of random noise, it models actual process physics:

```
plant state → actuators/disturbances → dynamic model → ideal variables
→ sensor model → fault injection → OPC UA tags
```

## Quick Start (uvx)

Run directly without installing — requires only [uv](https://docs.astral.sh/uv/):

```bash
# Run with bundled default config
uvx --from git+https://github.com/oriolrius/opc-ua-demo-server opcua-server

# Custom config
uvx --from git+https://github.com/oriolrius/opc-ua-demo-server opcua-server --config my-plant.yaml

# All options
uvx --from git+https://github.com/oriolrius/opc-ua-demo-server opcua-server --help
```

## Development Setup

```bash
uv sync
```

### Run

```bash
# Run with default config
uv run opcua-server

# Custom config, debug logging, file output
uv run opcua-server --config my-plant.yaml --log-level DEBUG --log-file server.log

# All options
uv run opcua-server --help
```

### Test

```bash
uv run pytest tests/ -v
```

## Architecture — 6 Layers

### Layer 1: Operating Modes
Finite state machine cycling through `STOPPED → STARTING → RUNNING → STOPPING → STOPPED` (plus `FAULT`). All process dynamics depend on the current state.

### Layer 2: Process Dynamics
Transfer functions via [python-control](https://python-control.readthedocs.io):
- **First-order** `K/(τs+1)` — thermal inertia, flow response, motor spinup
- **Second-order** `Kωn²/(s²+2ζωns+ωn²)` — vibration, oscillatory behavior
- **Integrator** `K/s` — tank levels, accumulators

Variables are **topologically sorted** so dependencies resolve correctly (e.g., `pump_speed → inlet_flow → tank_level`).

### Layer 3: Sensor Model
Transforms ideal process values into realistic measurements:
- Gaussian measurement noise
- Butterworth low-pass filter ([scipy.signal](https://docs.scipy.org/doc/scipy/reference/signal.html))
- ADC quantization
- Deadband suppression
- Physical range clamping

### Layer 4: Stochastic Disturbances
Ornstein-Uhlenbeck SDEs for colored noise with mean reversion — much more realistic than white noise for modeling drift, fluctuations, and process variability.

### Layer 5: Cross-Variable Dependence
Variables feed into each other through the process graph:
- `pump_speed` drives `inlet_flow`, `pump_current`, `line_pressure`, `bearing_temperature`, `vibration_rms`
- `inlet_flow - outlet_flow` drives `tank_level`
- `bearing_temperature` and `vibration_rms` drive alarm thresholds

### Layer 6: Fault Injection
Configurable fault scenarios:
| Type | Description |
|------|-------------|
| `growing_bias` | Slow calibration drift |
| `stuck_at` | Sensor frozen at fixed value |
| `dropout` | Intermittent signal loss |
| `spike` | Random transient spikes |

## Default Plant Model

| Node | ID | Type | Source | Description |
|------|----|------|--------|-------------|
| MachineState | 2001 | String | FSM | Operating mode |
| PumpSpeed | 2002 | Double | 1st-order + OU noise | Motor speed (rpm) |
| PumpCurrent | 2003 | Double | 1st-order from speed | Electrical load (A) |
| InletFlow | 2004 | Double | 1st-order from speed | Flow rate (L/min) |
| OutletFlow | 2005 | Double | 1st-order + OU noise | Drain flow (L/min) |
| TankLevel | 2006 | Double | Integrator (net flow) | Fill level (%) |
| LinePressure | 2007 | Double | 1st-order from speed | Line pressure (kPa) |
| BearingTemperature | 2008 | Double | 1st-order, τ=60s | Thermal model (C) |
| VibrationRMS | 2009 | Double | 2nd-order from speed | Structural vibration (mm/s) |
| QualityFlag | 2010 | Boolean | Derived | True when RUNNING + no alarms |
| AlarmCode | 2011 | UInt32 | Derived | Bitfield alarm code |

## Configuration

A default `config.yaml` is **bundled inside the package** — the server runs out of the box with no extra files. To customize the plant model:

```bash
# Dump the bundled default config as a starting point
opcua-server --dump-config > my-plant.yaml

# Edit my-plant.yaml, then run with it
opcua-server --config my-plant.yaml
```

The config file defines all plant behavior: operating modes, process dynamics, sensor models, fault injection, and OPC UA node mappings. See the inline documentation in the bundled config for the full reference.

## Connection

```
opc.tcp://localhost:4840/opcua/server/
```

PLC4X (e.g. Apache NiFi):
```
opcua:tcp://localhost:4840/opcua/server?securityPolicy=None
```
