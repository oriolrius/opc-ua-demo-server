"""
OPC-UA protocol integration tests.
Runs the real server (run_server) and verifies it via an OPC-UA client.
"""
import asyncio
import contextlib
import socket
from importlib import resources

import pytest
import pytest_asyncio
import yaml
from asyncua import Client, ua

from opcua_server.server import DATA_TYPE_MAP, run_server


@pytest.fixture
def config():
    text = resources.files("opcua_server").joinpath("config.yaml").read_text()
    config = yaml.safe_load(text)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        config["server"]["port"] = s.getsockname()[1]
    config["server"]["host"] = "127.0.0.1"
    return config


@contextlib.asynccontextmanager
async def running_client(config):
    """Start the server and yield a client connected to it."""
    srv = config["server"]
    task = asyncio.create_task(run_server(config, "WARNING", None))
    try:
        for _ in range(100):
            if task.done():
                break
            try:
                _, writer = await asyncio.open_connection(srv["host"], srv["port"])
                writer.close()
                break
            except OSError:
                await asyncio.sleep(0.1)
        if task.done():
            task.result()  # raises the startup error of the server
        url = f"opc.tcp://{srv['host']}:{srv['port']}{srv['endpoint_path']}"
        async with Client(url) as client:
            yield client
    finally:
        if task.done():
            task.result()  # raises the error that stopped the server
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


@pytest_asyncio.fixture
async def opcua_client(config):
    config["timing"]["publish_dt"] = 3600  # keep the initial values
    async with running_client(config) as client:
        yield client


async def test_values_are_published(config):
    """The simulation loop writes new values to the address space."""
    config["timing"]["publish_dt"] = 0.1
    config["machine"]["states"]["STOPPED"]["duration"] = 0.2
    async with running_client(config) as client:
        ns = await client.get_namespace_index(config["server"]["namespace"])
        state = client.get_node(ua.NodeId(2001, ns))
        for _ in range(100):
            if await state.read_value() != "STOPPED":
                return
            await asyncio.sleep(0.1)
    pytest.fail("Machine state did not change")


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


async def test_browse_paths(opcua_client, config):
    """Clients can find each variable by its browse path."""
    ns = await opcua_client.get_namespace_index(config["server"]["namespace"])
    for node_cfg in config["nodes"]:
        path = [ua.QualifiedName(part, ns) for part in node_cfg["folder"].split("/")]
        path.append(ua.QualifiedName(node_cfg["name"], 0))
        node = await opcua_client.nodes.objects.get_child(ua.RelativePath.from_browse_names(path))
        assert node.nodeid == ua.NodeId(node_cfg["node_id"], ns)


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
