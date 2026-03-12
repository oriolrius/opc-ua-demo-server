"""
OPC-UA Demo Server
Exposes simulated industrial variables defined in a YAML configuration file.
"""
import asyncio
import logging
import time
from pathlib import Path

import click
import yaml
from asyncua import Server, ua

from simulation import simulate

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"

DATA_TYPE_MAP = {
    "Boolean": (ua.VariantType.Boolean, bool),
    "SByte": (ua.VariantType.SByte, int),
    "Byte": (ua.VariantType.Byte, int),
    "Int16": (ua.VariantType.Int16, int),
    "UInt16": (ua.VariantType.UInt16, int),
    "Int32": (ua.VariantType.Int32, int),
    "UInt32": (ua.VariantType.UInt32, int),
    "Int64": (ua.VariantType.Int64, int),
    "UInt64": (ua.VariantType.UInt64, int),
    "Float": (ua.VariantType.Float, float),
    "Double": (ua.VariantType.Double, float),
    "String": (ua.VariantType.String, str),
}


def setup_logging(level: str, log_file: str | None = None):
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_file:
        handlers.append(logging.FileHandler(log_file))
    logging.basicConfig(level=getattr(logging, level), format=LOG_FORMAT, handlers=handlers)


def load_config(config_path: str) -> dict:
    with open(config_path) as f:
        return yaml.safe_load(f)


def cast_value(value, data_type: str):
    """Cast a simulated value to the appropriate Python type for OPC-UA."""
    _, python_type = DATA_TYPE_MAP.get(data_type, (None, float))
    if python_type is bool:
        return bool(round(value))
    if python_type is int:
        return int(round(value))
    return python_type(value)


async def run_server(config: dict, log_level: str, log_file: str | None):
    setup_logging(log_level, log_file)
    logger = logging.getLogger("opcua-server")

    srv_cfg = config["server"]
    host = srv_cfg.get("host", "0.0.0.0")
    port = srv_cfg.get("port", 4840)
    endpoint_path = srv_cfg.get("endpoint_path", "/opcua/server/")
    namespace = srv_cfg.get("namespace", "http://opcua-demo-server.example.com")
    interval = config.get("simulation", {}).get("interval", 2.0)

    endpoint = f"opc.tcp://{host}:{port}{endpoint_path}"

    server = Server()
    await server.init()
    server.set_endpoint(endpoint)
    ns = await server.register_namespace(namespace)

    # Create nodes from config
    sensors = await server.nodes.objects.add_object(ns, "Sensors")
    node_entries = []

    for node_cfg in config.get("nodes", []):
        name = node_cfg["name"]
        node_id = node_cfg["node_id"]
        data_type = node_cfg.get("data_type", "Double")
        initial = node_cfg.get("initial_value", 0)
        writable = node_cfg.get("writable", True)

        variant_type, _ = DATA_TYPE_MAP.get(data_type, (ua.VariantType.Double, float))
        initial = cast_value(initial, data_type)

        var = await sensors.add_variable(
            ua.NodeId(node_id, ns), name,
            ua.Variant(initial, variant_type),
        )

        if writable:
            await var.set_writable()

        sim_cfg = node_cfg.get("simulation", {})
        node_entries.append({
            "var": var,
            "name": name,
            "data_type": data_type,
            "sim_type": sim_cfg.get("type", "constant"),
            "sim_params": {k: v for k, v in sim_cfg.items() if k not in ("type", "modifiers")},
            "modifiers": sim_cfg.get("modifiers", []),
        })

        unit = node_cfg.get("unit", "")
        logger.info("  %s (ns=%d;i=%d) [%s] %s = %s",
                     name, ns, node_id, data_type, f"({unit})" if unit else "", initial)

    logger.info("OPC-UA Server started at %s", endpoint)
    logger.info("Namespace: %s (index: %d)", namespace, ns)
    logger.info("Nodes: %d, update interval: %.1fs", len(node_entries), interval)

    t0 = time.monotonic()

    async with server:
        while True:
            await asyncio.sleep(interval)
            t = time.monotonic() - t0

            values = {}
            for entry in node_entries:
                current = await entry["var"].get_value()
                # For bool, convert to numeric for simulation then cast back
                if isinstance(current, bool):
                    current = float(current)
                raw = simulate(entry["sim_type"], t, float(current),
                               entry["sim_params"], entry["modifiers"])
                value = cast_value(raw, entry["data_type"])
                await entry["var"].write_value(value)
                values[entry["name"]] = value

            logger.debug("t=%.1f %s", t, values)


@click.command()
@click.option("--config", "config_path", default="config.yaml", show_default=True,
              type=click.Path(exists=True), help="Path to YAML configuration file.")
@click.option("--log-level", default="INFO", show_default=True,
              type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
              help="Logging level.")
@click.option("--log-file", default=None, type=click.Path(), help="Also write logs to this file.")
def main(config_path: str, log_level: str, log_file: str | None):
    """OPC-UA demo server with YAML-configured simulated variables."""
    config = load_config(config_path)
    asyncio.run(run_server(config, log_level.upper(), log_file))


if __name__ == "__main__":
    main()
