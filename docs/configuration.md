# Configuration Reference

The server is fully configured through a single YAML file. To get a starting point:

```bash
opcua-server --dump-config > my-plant.yaml
opcua-server --config my-plant.yaml
```

The config has seven top-level sections: [`server`](#server), [`timing`](#timing), [`machine`](#machine-states), [`process`](#process-dynamics), [`nodes`](#address-space-nodes), [`alarms`](#alarms), and [`faults`](#fault-injection).

---

## Server

```yaml
server:
  host: 0.0.0.0
  port: 4840
  endpoint_path: /opcua/server/
  namespace: http://opcua-demo-server.example.com
```

| Field | Description |
|-------|-------------|
| `host` | Bind address. Use `0.0.0.0` for all interfaces, `127.0.0.1` for localhost only. |
| `port` | OPC UA TCP port. Standard is `4840`. |
| `endpoint_path` | URL path appended after `host:port`. |
| `namespace` | OPC UA namespace URI. Clients use this to resolve node IDs. |

The full endpoint becomes `opc.tcp://{host}:{port}{endpoint_path}`.

---

## Timing

```yaml
timing:
  physics_dt: 0.1      # seconds
  publish_dt: 1.0      # seconds
```

| Field | Description |
|-------|-------------|
| `physics_dt` | Internal physics simulation step. Smaller = more accurate but more CPU. |
| `publish_dt` | How often values are written to OPC UA nodes. This is the update rate clients see. |

The simulator runs `publish_dt / physics_dt` physics steps per publish cycle.

---

## Machine States

A finite state machine that cycles automatically. All process dynamics respond to the current state.

```yaml
machine:
  initial_state: STOPPED
  states:
    STOPPED:
      duration: 10.0
      next: STARTING
    STARTING:
      duration: 15.0
      next: RUNNING
    RUNNING:
      duration: 300.0
      next: STOPPING
    STOPPING:
      duration: 10.0
      next: STOPPED
    FAULT:
      duration: 30.0
      next: STOPPED
```

| Field | Description |
|-------|-------------|
| `initial_state` | State the machine starts in. |
| `states.<NAME>.duration` | Seconds to remain in this state before transitioning. |
| `states.<NAME>.next` | Target state after `duration` elapses. |

You can add custom states (e.g., `WARMUP`, `COOLDOWN`). States referenced in `next` must exist. Process variables use the state name in their `setpoints` to determine target values.

---

## Process Dynamics

Each entry under `process` defines a simulated variable with a transfer function.

```yaml
process:
  my_variable:
    dynamics: first_order       # first_order | second_order | integrator
    gain: 1.0
    time_constant: 3.0          # first_order only
    natural_freq: 2.0           # second_order only (Hz)
    damping: 0.7                # second_order only
    base: 0.0                   # constant offset added to output
    initial: 0.0                # starting value
    limits: [0, 100]            # [min, max] clamp
    # Input source (pick one):
    setpoints:                  # driven by machine state
      RUNNING: 100.0
      STOPPED: 0.0
    input: other_variable       # driven by one variable
    inputs:                     # driven by weighted sum
      - source: var_a
        gain: 1.0
      - source: var_b
        gain: -1.0
    disturbance:                # optional stochastic noise
      type: ornstein_uhlenbeck  # ornstein_uhlenbeck | white
      sigma: 1.0
      theta: 0.5                # ornstein_uhlenbeck only: mean reversion rate
```

### Dynamics types

| Type | Transfer function | Key parameters | Use for |
|------|-------------------|----------------|---------|
| `first_order` | `K / (τs + 1)` | `gain`, `time_constant` | Temperature, flow, pressure response |
| `second_order` | `Kωn² / (s² + 2ζωns + ωn²)` | `gain`, `natural_freq`, `damping` | Vibration, oscillatory systems |
| `integrator` | `K / s` | `gain` | Tank levels, counters, accumulators |

### Input sources

Each variable needs exactly one input source:

- **`setpoints`** — value is set directly per machine state. Use for root variables (e.g., pump speed).
- **`input`** — follows another process variable through the transfer function. Use for dependent variables (e.g., flow from pump speed).
- **`inputs`** — weighted sum of multiple variables. Use for net balances (e.g., tank level from inlet minus outlet flow).

Variables are **topologically sorted** automatically — dependencies always resolve before dependents.

### Disturbances

| Type | Description |
|------|-------------|
| `ornstein_uhlenbeck` | Colored noise with mean reversion. Realistic for drift and slow fluctuations. `theta` controls how fast noise reverts to zero. |
| `white` | Independent Gaussian noise each step. Suitable for electrical noise. |

---

## Address Space (Nodes)

The `nodes` list defines the OPC UA address space: the folder tree, variable names, data types, and how each node gets its value from the simulation.

### How the folder tree works

The `folder` field uses slash-separated paths to create a **hierarchical folder tree** under the OPC UA Objects node. Folders are created automatically — you just declare the path you want.

```yaml
nodes:
  - name: Speed
    folder: Plant/Pump
    node_id: 2002
    ...
```

This creates:

```
Objects/
  Plant/              (folder, auto-created)
    Pump/             (folder, auto-created)
      Speed           (variable, node_id=2002)
```

You can nest as deep as you want:

```yaml
  - name: Pressure
    folder: Factory/Building1/Line3/Pump
    node_id: 3001
    ...
```

### Node fields

```yaml
- name: Speed                  # Browse name in OPC UA
  folder: Plant/Pump           # Folder path (slash-separated, auto-created)
  node_id: 2002                # Numeric node ID (must be unique)
  data_type: Double            # OPC UA data type
  source: pump_speed           # Which process variable feeds this node
  unit: rpm                    # Informational (logged at startup)
  writable: false              # Allow OPC UA clients to write (default: false)
  sensor:                      # Optional sensor model (see below)
    noise_std: 3.0
    quantization: 1.0
    clamp: [0, 3600]
```

| Field | Required | Description |
|-------|----------|-------------|
| `name` | yes | OPC UA browse name for the variable. |
| `folder` | no | Slash-separated folder path. Default: `Plant`. |
| `node_id` | yes | Numeric identifier within the namespace. Must be unique. |
| `data_type` | no | OPC UA data type. Default: `Double`. |
| `source` | yes | Process variable name, or a special source (see below). |
| `unit` | no | Engineering unit (informational only). |
| `writable` | no | If `true`, OPC UA clients can write to this node. Default: `false`. |
| `sensor` | no | Sensor model applied to the raw process value. |

### Supported data types

| Data type | Python type | Use for |
|-----------|-------------|---------|
| `Boolean` | `bool` | Flags, quality indicators |
| `SByte` | `int` | Signed 8-bit |
| `Byte` | `int` | Unsigned 8-bit |
| `Int16` | `int` | Signed 16-bit |
| `UInt16` | `int` | Unsigned 16-bit |
| `Int32` | `int` | Signed 32-bit |
| `UInt32` | `int` | Alarm codes, counters |
| `Int64` | `int` | Signed 64-bit |
| `UInt64` | `int` | Unsigned 64-bit |
| `Float` | `float` | 32-bit float |
| `Double` | `float` | 64-bit float (most analog signals) |
| `String` | `str` | Machine state, text |

### Special sources

These built-in sources provide computed values:

| Source | Description |
|--------|-------------|
| `$machine_state` | Current FSM state as a string (e.g., `"RUNNING"`). |
| `$quality_flag` | `true` when machine is `RUNNING` and no alarms are active. |
| `$alarm_code` | Bitfield `UInt32` combining all active alarm codes. |

### Sensor model

Applied between the raw process value and the OPC UA node. All fields are optional:

```yaml
sensor:
  noise_std: 0.5          # Gaussian measurement noise (std deviation)
  lpf_cutoff: 0.2         # Butterworth low-pass filter cutoff (Hz)
  lpf_order: 2            # Filter order (default: 2)
  quantization: 0.1       # ADC step size
  deadband: 0.5           # Suppress changes smaller than this
  clamp: [0, 100]         # [min, max] physical range
```

Processing order: noise -> low-pass filter -> quantization -> deadband -> clamp.

---

## Alarms

Threshold-based alarms that feed into the `$alarm_code` bitfield.

```yaml
alarms:
  - source: bearing_temperature    # process variable to monitor
    condition: ">"                 # > | < | >= | <=
    threshold: 80.0
    code: 1                        # bit to set when triggered
```

Multiple alarms can fire simultaneously — their codes are OR'd together. The `$alarm_code` special source also sets bit 4 (`16`) when the machine is in `FAULT` state.

Plan your codes as a bitfield so clients can decode individual alarms:

| Bit | Code | Meaning |
|-----|------|---------|
| 0 | 1 | High bearing temperature |
| 1 | 2 | High vibration |
| 2 | 4 | Low tank level |
| 3 | 8 | High tank level |
| 4 | 16 | Machine FAULT state |

---

## Fault Injection

Simulates sensor failures and degradation. Faults target nodes by their full `folder/name` path.

```yaml
faults:
  - name: bearing_wear               # descriptive label
    target: Plant/Bearing/VibrationRMS  # folder/name of the node
    type: growing_bias
    trigger_after: 600                # seconds before fault activates
    duration: 300                     # how long the fault lasts
    # Type-specific parameters:
    rate_per_hour: 0.5                # growing_bias: drift rate
```

### Fault types

| Type | Parameters | Effect |
|------|-----------|--------|
| `growing_bias` | `rate_per_hour` | Adds a slowly increasing offset (calibration drift). |
| `stuck_at` | `value` | Freezes the reading at a fixed value. |
| `dropout` | `probability` | Each publish cycle has `probability` chance of returning the last good value instead of current. |
| `spike` | `probability`, `magnitude` | Random transient spikes of +/- `magnitude`. |

Set `duration: .inf` for permanent faults.

---

## Customization Examples

### Add a new variable and node

1. Define the process physics:

```yaml
process:
  coolant_temp:
    dynamics: first_order
    time_constant: 30.0
    gain: 0.015
    input: pump_speed
    base: 20.0
    limits: [10, 95]
```

2. Expose it as an OPC UA node:

```yaml
nodes:
  - name: CoolantTemp
    folder: Plant/Cooling
    node_id: 2020
    source: coolant_temp
    data_type: Double
    unit: C
    sensor:
      noise_std: 0.3
      clamp: [10, 95]
```

### Reorganize the folder tree

Just change the `folder` paths — no code changes needed:

```yaml
nodes:
  - name: Speed
    folder: Factory/Line1/Pump        # was Plant/Pump
    node_id: 2002
    source: pump_speed
    ...

  - name: Level
    folder: Factory/Line1/Tank        # was Plant/Tank
    node_id: 2006
    source: tank_level
    ...
```

### Add a custom machine state

```yaml
machine:
  initial_state: STOPPED
  states:
    STOPPED:
      duration: 10.0
      next: WARMUP
    WARMUP:
      duration: 30.0
      next: RUNNING
    RUNNING:
      duration: 300.0
      next: COOLDOWN
    COOLDOWN:
      duration: 20.0
      next: STOPPED

process:
  pump_speed:
    setpoints:
      STOPPED: 0.0
      WARMUP: 400.0
      RUNNING: 1450.0
      COOLDOWN: 200.0
```
