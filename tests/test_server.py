"""
OPC-UA protocol integration tests.
Starts a real server and verifies nodes via OPC-UA client.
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

        var = await sensors.add_variable(
            ua.NodeId(node_cfg["node_id"], ns), node_cfg["name"],
            ua.Variant(initial, variant_type),
        )
        if node_cfg.get("writable", False):
            await var.set_writable()

    async with server:
        yield server


@pytest_asyncio.fixture
async def opcua_client(opcua_server):
    client = Client(ENDPOINT)
    async with client:
        yield client


async def test_namespace_registered(opcua_client, config):
    namespaces = await opcua_client.get_namespace_array()
    assert config["server"]["namespace"] in namespaces


async def test_all_nodes_exist(opcua_client, config):
    ns = await opcua_client.get_namespace_index(config["server"]["namespace"])
    for node_cfg in config["nodes"]:
        node = opcua_client.get_node(ua.NodeId(node_cfg["node_id"], ns))
        value = await node.read_value()
        assert value is not None, f"Node {node_cfg['name']} returned None"


async def test_node_data_types(opcua_client, config):
    ns = await opcua_client.get_namespace_index(config["server"]["namespace"])
    for node_cfg in config["nodes"]:
        data_type = node_cfg.get("data_type", "Double")
        variant_type, _ = DATA_TYPE_MAP.get(data_type, (ua.VariantType.Double, float))
        node = opcua_client.get_node(ua.NodeId(node_cfg["node_id"], ns))
        actual_type = await node.read_data_type_as_variant_type()
        assert actual_type == variant_type, f"{node_cfg['name']}: {actual_type} != {variant_type}"


async def test_machine_state_is_string(opcua_client, config):
    ns = await opcua_client.get_namespace_index(config["server"]["namespace"])
    node = opcua_client.get_node(ua.NodeId(2001, ns))
    value = await node.read_value()
    assert isinstance(value, str)
    assert value == config["machine"]["initial_state"]


async def test_browse_sensors_folder(opcua_client, config):
    ns = await opcua_client.get_namespace_index(config["server"]["namespace"])
    objects = opcua_client.nodes.objects
    children = await objects.get_children()

    sensors_node = None
    for child in children:
        name = await child.read_browse_name()
        if name.Name == "Sensors":
            sensors_node = child
            break
    assert sensors_node is not None

    variables = await sensors_node.get_children()
    var_names = []
    for v in variables:
        name = await v.read_browse_name()
        var_names.append(name.Name)

    expected = {n["name"] for n in config["nodes"]}
    assert expected.issubset(set(var_names))
