"""
Integration test: starts a server from config.yaml and verifies all nodes via OPC-UA.
"""
import sys
from pathlib import Path

import pytest
import pytest_asyncio
import yaml
from asyncua import Client, Server, ua

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from server import DATA_TYPE_MAP, cast_value

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"
ENDPOINT = "opc.tcp://localhost:4840/opcua/server/"


@pytest_asyncio.fixture
async def config():
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


@pytest_asyncio.fixture
async def opcua_server(config):
    server = Server()
    await server.init()
    server.set_endpoint(ENDPOINT)

    ns = await server.register_namespace(config["server"]["namespace"])
    sensors = await server.nodes.objects.add_object(ns, "Sensors")

    for node_cfg in config["nodes"]:
        data_type = node_cfg.get("data_type", "Double")
        variant_type, _ = DATA_TYPE_MAP.get(data_type, (ua.VariantType.Double, float))
        initial = cast_value(node_cfg.get("initial_value", 0), data_type)

        var = await sensors.add_variable(
            ua.NodeId(node_cfg["node_id"], ns),
            node_cfg["name"],
            ua.Variant(initial, variant_type),
        )
        if node_cfg.get("writable", True):
            await var.set_writable()

    async with server:
        yield server


@pytest_asyncio.fixture
async def opcua_client(opcua_server):
    client = Client(ENDPOINT)
    async with client:
        yield client


async def test_all_config_nodes_exist(opcua_client, config):
    ns = await opcua_client.get_namespace_index(config["server"]["namespace"])
    for node_cfg in config["nodes"]:
        node = opcua_client.get_node(ua.NodeId(node_cfg["node_id"], ns))
        value = await node.read_value()
        assert value is not None, f"Node {node_cfg['name']} returned None"


async def test_config_node_initial_values(opcua_client, config):
    ns = await opcua_client.get_namespace_index(config["server"]["namespace"])
    for node_cfg in config["nodes"]:
        node = opcua_client.get_node(ua.NodeId(node_cfg["node_id"], ns))
        value = await node.read_value()
        expected = cast_value(node_cfg.get("initial_value", 0), node_cfg.get("data_type", "Double"))
        assert value == expected, f"{node_cfg['name']}: got {value}, expected {expected}"


async def test_config_node_data_types(opcua_client, config):
    ns = await opcua_client.get_namespace_index(config["server"]["namespace"])
    for node_cfg in config["nodes"]:
        data_type = node_cfg.get("data_type", "Double")
        variant_type, _ = DATA_TYPE_MAP.get(data_type, (ua.VariantType.Double, float))
        node = opcua_client.get_node(ua.NodeId(node_cfg["node_id"], ns))
        actual_type = await node.read_data_type_as_variant_type()
        assert actual_type == variant_type, f"{node_cfg['name']}: got {actual_type}, expected {variant_type}"
