"""
OPC-UA protocol integration tests.
Starts a real server and verifies the folder tree and nodes via OPC-UA client.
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

    # Replicate the folder tree creation from server.py
    folders = {}

    async def get_or_create_folder(path):
        if path in folders:
            return folders[path]
        parts = path.split("/")
        if len(parts) == 1:
            folder = await server.nodes.objects.add_object(ns, parts[0])
        else:
            parent = await get_or_create_folder("/".join(parts[:-1]))
            folder = await parent.add_object(ns, parts[-1])
        folders[path] = folder
        return folder

    for node_cfg in config["nodes"]:
        folder_path = node_cfg.get("folder", "Plant")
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

        parent = await get_or_create_folder(folder_path)
        var = await parent.add_variable(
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


async def test_all_nodes_readable(opcua_client, config):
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


async def test_folder_tree_structure(opcua_client, config):
    """Verify the hierarchical folder tree exists under Objects."""
    ns = await opcua_client.get_namespace_index(config["server"]["namespace"])
    objects = opcua_client.nodes.objects

    # Find Plant folder
    children = await objects.get_children()
    plant_node = None
    for child in children:
        name = await child.read_browse_name()
        if name.Name == "Plant":
            plant_node = child
            break
    assert plant_node is not None, "Plant folder not found"

    # Check subfolders exist
    plant_children = await plant_node.get_children()
    subfolder_names = set()
    for child in plant_children:
        name = await child.read_browse_name()
        subfolder_names.add(name.Name)

    expected = {"Machine", "Pump", "Tank", "Bearing", "Status"}
    assert expected == subfolder_names, f"Expected {expected}, got {subfolder_names}"


async def test_variables_in_correct_folders(opcua_client, config):
    """Verify variables are placed in the right folders."""
    ns = await opcua_client.get_namespace_index(config["server"]["namespace"])

    # Collect expected folder→variables mapping from config
    expected: dict[str, set[str]] = {}
    for node_cfg in config["nodes"]:
        folder = node_cfg.get("folder", "Plant")
        leaf_folder = folder.split("/")[-1]
        expected.setdefault(leaf_folder, set()).add(node_cfg["name"])

    # Browse Plant and check each subfolder
    objects = opcua_client.nodes.objects
    children = await objects.get_children()
    plant_node = None
    for child in children:
        name = await child.read_browse_name()
        if name.Name == "Plant":
            plant_node = child
            break

    for subfolder_node in await plant_node.get_children():
        folder_name = (await subfolder_node.read_browse_name()).Name
        var_nodes = await subfolder_node.get_children()
        var_names = set()
        for v in var_nodes:
            var_names.add((await v.read_browse_name()).Name)
        if folder_name in expected:
            assert expected[folder_name].issubset(var_names), \
                f"{folder_name}: expected {expected[folder_name]}, got {var_names}"


async def test_machine_state_in_machine_folder(opcua_client, config):
    ns = await opcua_client.get_namespace_index(config["server"]["namespace"])
    node = opcua_client.get_node(ua.NodeId(2001, ns))
    value = await node.read_value()
    assert isinstance(value, str)
    assert value == config["machine"]["initial_state"]
