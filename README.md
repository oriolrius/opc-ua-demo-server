# OPC-UA Demo Server

A minimal OPC-UA server for testing and development. Provides two simulated sensor values (temperature and pressure) that update every 2 seconds with a random walk pattern.

## Setup

```bash
uv sync
```

## Run

```bash
# Run with defaults (console logging)
uv run src/server.py

# Custom port and log level
uv run src/server.py --port 4841 --log-level DEBUG

# Log to console and file simultaneously
uv run src/server.py --log-file server.log

# All options
uv run src/server.py --help
```

## Test

```bash
uv run pytest tests/ -v
```

## Server Info

- **Endpoint**: `opc.tcp://0.0.0.0:4840/opcua/server/`
- **Namespace**: `http://opcua-demo-server.example.com` (namespace index: 2)
- **Update Interval**: Every 2 seconds
- **Variables**:
  - **Temperature**: Node ID `ns=2;i=1001` (18-25 C with random walk)
  - **Pressure**: Node ID `ns=2;i=1002` (100-102 kPa with random walk)

## Connection Examples

From localhost:
```
opc.tcp://localhost:4840/opcua/server/
```

PLC4X connection string (e.g. from Apache NiFi):
```
opcua:tcp://localhost:4840/opcua/server?securityPolicy=None
```

### PLC4X Field Addresses

```
Temperature: ns=2;i=1001
Pressure: ns=2;i=1002
```

## Example: Apache NiFi Plc4xSourceProcessor Configuration

| Property | Value |
|----------|-------|
| PLC connection String | `opcua:tcp://<host>:4840/opcua/server?securityPolicy=None` |
| Address Access Strategy | `property-address` |
| Request Timeout | `10000` ms |
| Temperature (dynamic) | `ns=2;i=1001` |
| Pressure (dynamic) | `ns=2;i=1002` |

## Monitoring

```bash
# If using --log-file, tail it
tail -f server.log
```
