# AGENTS.md

## Project

OPC-UA demo server with layered industrial signal simulation. Single YAML config defines the full OPC UA address space, process physics, sensor models, and fault injection.

## Commands

```bash
uv sync                         # install deps
uv run opcua-server             # run server
uv run pytest tests/ -v         # run all tests
uv run cz bump                  # bump version (commitizen)
```

## Structure

```
opcua_server/           # installable package
  server.py             # CLI entry point (click), OPC UA server loop
  simulator.py          # orchestrates all 6 simulation layers
  machine.py            # Layer 1: FSM operating modes
  process.py            # Layer 2+4: transfer functions + stochastic disturbances
  sensors.py            # Layer 3: noise, filter, quantization, deadband, clamp
  faults.py             # Layer 6: growing_bias, stuck_at, dropout, spike
  config.yaml           # bundled default config (single source of truth)
tests/                  # pytest + pytest-asyncio, imports from opcua_server.*
docs/                   # configuration.md, default-plant.md
```

## Conventions

- Conventional commits (`feat:`, `fix:`, `refactor:`, `docs:`) — commitizen enforced
- Version bumps via `cz bump` (reads commit types, tags `vX.Y.Z`)
- Releases via `gh release create vX.Y.Z --generate-notes`
- Package uses relative imports (`.machine`, `.simulator`, etc.)
- Config bundled via `importlib.resources`; `--dump-config` to extract
- Tests use the bundled config, not a root-level file
- CI (`.github/workflows/tests.yml`): tests on Python 3.11–3.14 with `uv.lock`, and the README quick start with the newest dependencies; also runs weekly
