# OPC-UA Demo Server

A YAML-configured OPC-UA server for testing and development. Exposes simulated industrial sensor variables with configurable signal generators.

## Setup

```bash
uv sync
```

## Run

```bash
# Run with default config (config.yaml)
uv run src/server.py

# Custom config file
uv run src/server.py --config my-config.yaml

# With debug logging and file output
uv run src/server.py --log-level DEBUG --log-file server.log

# All options
uv run src/server.py --help
```

## Test

```bash
uv run pytest tests/ -v
```

## Configuration

All nodes and simulation parameters are defined in `config.yaml`. See the file for the full example with 9 pre-configured variables.

### Simulation Types

| Type | Description | Key Parameters |
|------|-------------|----------------|
| `sine` | Sinusoidal wave | `amplitude`, `period`, `offset` |
| `sawtooth` | Linear ramp, resets at period | `min`, `max`, `period` |
| `triangle` | Ramp up then down | `min`, `max`, `period` |
| `square` | Alternates high/low | `period`, `high`, `low` |
| `random_walk` | Cumulative random steps | `step_size` |
| `gaussian` | Random around mean | `mean`, `std` |
| `counter` | Incrementing counter | `step`, `max` |
| `constant` | Fixed value | _(none)_ |

### Modifiers

Applied on top of any signal generator:

| Modifier | Description | Parameters |
|----------|-------------|------------|
| `noise` | Additive Gaussian noise | `std` |
| `clamp` | Hard min/max limits | `min`, `max` |

### Supported Data Types

`Boolean`, `Byte`, `SByte`, `Int16`, `UInt16`, `Int32`, `UInt32`, `Int64`, `UInt64`, `Float`, `Double`, `String`

### Example Node Definition

```yaml
nodes:
  - name: Temperature
    node_id: 1001
    data_type: Double
    initial_value: 20.0
    writable: true
    unit: "C"
    description: "Ambient temperature sensor"
    simulation:
      type: sine
      amplitude: 3.0
      period: 120.0
      offset: 21.5
      modifiers:
        - type: noise
          std: 0.2
        - type: clamp
          min: 18.0
          max: 25.0
```

## Default Variables

| Name | Node ID | Type | Unit | Simulation |
|------|---------|------|------|------------|
| Temperature | `ns=2;i=1001` | Double | C | sine + noise |
| Pressure | `ns=2;i=1002` | Double | kPa | random walk |
| Humidity | `ns=2;i=1003` | Double | %RH | sine + noise |
| FlowRate | `ns=2;i=1004` | Double | L/min | sawtooth + noise |
| MotorSpeed | `ns=2;i=1005` | Double | rpm | gaussian |
| TankLevel | `ns=2;i=1006` | Double | % | triangle |
| CompressorState | `ns=2;i=1007` | Boolean | - | square |
| ProductionCounter | `ns=2;i=1008` | UInt32 | units | counter |
| Setpoint | `ns=2;i=1009` | Double | C | constant |

## Connection Examples

```
opc.tcp://localhost:4840/opcua/server/
```

PLC4X (e.g. Apache NiFi):
```
opcua:tcp://localhost:4840/opcua/server?securityPolicy=None
```
