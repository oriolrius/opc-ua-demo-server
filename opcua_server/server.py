"""
OPC-UA Demo Server — publishes plant simulation values.

The server loads a YAML config that defines a complete layered signal model:
  plant state → process dynamics → sensor model → fault injection → OPC UA
"""
import asyncio
import logging
from importlib import resources

import click
import yaml
from asyncua import Server, ua

from .simulator import PlantSimulator

DEFAULT_CONFIG = str(resources.files("opcua_server").joinpath("config.yaml"))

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
    logging.basicConfig(level=logging.WARNING, format=LOG_FORMAT, handlers=handlers)
    # Our logger at the requested level; asyncua stays at WARNING
    logging.getLogger("opcua-server").setLevel(getattr(logging, level))


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def cast_value(value, data_type: str):
    """Cast to native Python type that asyncua accepts (no numpy types)."""
    _, python_type = DATA_TYPE_MAP.get(data_type, (None, float))
    if python_type is bool:
        return bool(int(value)) if isinstance(value, (int, float)) else bool(value)
    if python_type is int:
        return int(round(float(value))) if not isinstance(value, str) else int(value)
    if python_type is str:
        return str(value)
    return float(value)


async def run_server(config: dict, log_level: str, log_file: str | None):
    setup_logging(log_level, log_file)
    logger = logging.getLogger("opcua-server")

    srv_cfg = config["server"]
    endpoint = f"opc.tcp://{srv_cfg['host']}:{srv_cfg['port']}{srv_cfg['endpoint_path']}"
    namespace = srv_cfg["namespace"]

    # --- OPC UA server setup ---
    server = Server()
    await server.init()
    server.set_endpoint(endpoint)
    ns = await server.register_namespace(namespace)

    # Build OPC UA folder tree from node configs
    folders: dict[str, any] = {}
    opcua_nodes: dict[str, any] = {}

    async def get_or_create_folder(path: str):
        """Recursively create nested OPC UA folders from a slash-separated path."""
        if path in folders:
            return folders[path]
        parts = path.split("/")
        if len(parts) == 1:
            folder = await server.nodes.objects.add_object(ns, parts[0])
        else:
            parent_path = "/".join(parts[:-1])
            parent = await get_or_create_folder(parent_path)
            folder = await parent.add_object(ns, parts[-1])
        folders[path] = folder
        return folder

    for node_cfg in config.get("nodes", []):
        name = node_cfg["name"]
        folder_path = node_cfg.get("folder", "Plant")
        data_type = node_cfg.get("data_type", "Double")
        variant_type, python_type = DATA_TYPE_MAP.get(data_type, (ua.VariantType.Double, float))

        # Determine initial value
        source = node_cfg.get("source", "")
        if source == "$machine_state":
            initial = config["machine"]["initial_state"]
        elif source == "$quality_flag":
            initial = False
        elif source == "$alarm_code":
            initial = 0
        else:
            proc_cfg = config.get("process", {}).get(source, {})
            initial = proc_cfg.get("initial", 0)
        initial = cast_value(initial, data_type)

        parent = await get_or_create_folder(folder_path)
        # Browse names stay in namespace 0, as in all earlier releases, so that
        # clients that use browse paths keep working.
        var = await parent.add_variable_with_id(
            ua.NodeId(node_cfg["node_id"], ns), ua.QualifiedName(name, 0),
            ua.Variant(initial, variant_type),
        )
        if node_cfg.get("writable", False):
            await var.set_writable()

        node_key = f"{folder_path}/{name}"
        opcua_nodes[node_key] = (var, data_type)

        unit = node_cfg.get("unit", "")
        logger.info("  %s/%s (ns=%d;i=%d) [%s] %s",
                     folder_path, name, ns, node_cfg["node_id"], data_type,
                     f"({unit})" if unit else "")

    logger.info("OPC-UA Server started at %s", endpoint)
    logger.info("Namespace: %s (index: %d)", namespace, ns)
    logger.info("Nodes: %d", len(opcua_nodes))

    # --- Plant simulator ---
    sim = PlantSimulator(config)
    publish_dt = config.get("timing", {}).get("publish_dt", 1.0)

    logger.info("Simulator: physics_dt=%.2fs, publish_dt=%.1fs, faults=%d",
                sim.physics_dt, publish_dt, sum(len(v) for v in sim.faults.faults.values()))

    async with server:
        while True:
            await asyncio.sleep(publish_dt)
            values = sim.step()

            for name, value in values.items():
                if name in opcua_nodes:
                    var, data_type = opcua_nodes[name]
                    variant_type, _ = DATA_TYPE_MAP.get(data_type, (ua.VariantType.Double, float))
                    casted = cast_value(value, data_type)
                    await var.write_value(casted, variant_type)

            logger.debug("[%s] t=%.0fs %s",
                         sim.machine.state, sim.elapsed,
                         {k: (f"{v:.2f}" if isinstance(v, float) else v)
                          for k, v in values.items()})


@click.command()
@click.option("--config", "config_path", default=DEFAULT_CONFIG, show_default="bundled",
              type=click.Path(exists=True), help="Path to YAML configuration file.")
@click.option("--dump-config", is_flag=True, help="Print the bundled default config to stdout and exit.")
@click.option("--log-level", default="INFO", show_default=True,
              type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
              help="Logging level.")
@click.option("--log-file", default=None, type=click.Path(), help="Also write logs to this file.")
def main(config_path: str, dump_config: bool, log_level: str, log_file: str | None):
    """OPC-UA demo server with layered plant simulation."""
    if dump_config:
        print(resources.files("opcua_server").joinpath("config.yaml").read_text())
        return
    config = load_config(config_path)
    asyncio.run(run_server(config, log_level.upper(), log_file))


if __name__ == "__main__":
    main()
