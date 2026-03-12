"""
Integration tests for the OPC-UA server.
Starts a real server and connects to it via OPC-UA protocol.
"""
import pytest
import pytest_asyncio
from asyncua import Client, Server, ua

ENDPOINT = "opc.tcp://localhost:4840/opcua/server/"
NAMESPACE = "http://opcua-demo-server.example.com"


@pytest_asyncio.fixture
async def opcua_server():
    server = Server()
    await server.init()
    server.set_endpoint(ENDPOINT)

    ns = await server.register_namespace(NAMESPACE)

    sensors = await server.nodes.objects.add_object(ns, "Sensors")
    temp = await sensors.add_variable(ua.NodeId(1001, ns), "Temperature", 20.0)
    pres = await sensors.add_variable(ua.NodeId(1002, ns), "Pressure", 101.3)
    await temp.set_writable()
    await pres.set_writable()

    async with server:
        yield server


@pytest_asyncio.fixture
async def opcua_client(opcua_server):
    client = Client(ENDPOINT)
    async with client:
        yield client


async def test_connect_and_read_namespace(opcua_client):
    namespaces = await opcua_client.get_namespace_array()
    assert NAMESPACE in namespaces


async def test_read_temperature(opcua_client):
    ns = await opcua_client.get_namespace_index(NAMESPACE)
    node = opcua_client.get_node(ua.NodeId(1001, ns))
    value = await node.read_value()
    assert isinstance(value, float)
    assert value == pytest.approx(20.0)


async def test_read_pressure(opcua_client):
    ns = await opcua_client.get_namespace_index(NAMESPACE)
    node = opcua_client.get_node(ua.NodeId(1002, ns))
    value = await node.read_value()
    assert isinstance(value, float)
    assert value == pytest.approx(101.3)


async def test_write_and_read_back(opcua_client):
    ns = await opcua_client.get_namespace_index(NAMESPACE)
    temp_node = opcua_client.get_node(ua.NodeId(1001, ns))

    await temp_node.write_value(22.5)
    value = await temp_node.read_value()
    assert value == pytest.approx(22.5)


async def test_browse_sensors_folder(opcua_client):
    ns = await opcua_client.get_namespace_index(NAMESPACE)
    objects = opcua_client.nodes.objects
    children = await objects.get_children()
    sensor_names = []
    for child in children:
        name = await child.read_browse_name()
        if name.NamespaceIndex == ns:
            sensor_names.append(name.Name)
    assert "Sensors" in sensor_names

    # Browse inside Sensors folder by finding the actual node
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
    assert "Temperature" in var_names
    assert "Pressure" in var_names


async def test_node_data_types(opcua_client):
    ns = await opcua_client.get_namespace_index(NAMESPACE)

    temp_node = opcua_client.get_node(ua.NodeId(1001, ns))
    pres_node = opcua_client.get_node(ua.NodeId(1002, ns))

    temp_dtype = await temp_node.read_data_type_as_variant_type()
    pres_dtype = await pres_node.read_data_type_as_variant_type()

    assert temp_dtype == ua.VariantType.Double
    assert pres_dtype == ua.VariantType.Double
