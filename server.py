"""
Simple OPC-UA Server
Provides two variables: temperature and pressure with simulated values
"""
import asyncio
import logging
import random
from asyncua import Server

async def main():
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("opcua-server")

    # Create and configure server
    server = Server()
    await server.init()
    server.set_endpoint("opc.tcp://0.0.0.0:4840/opcua/server/")

    # Register custom namespace
    namespace_idx = await server.register_namespace("http://miimetiq.io")

    # Create a folder and add variables with numeric node IDs
    sensors = await server.nodes.objects.add_object(namespace_idx, "Sensors")

    # Use add_variable with numeric node IDs
    from asyncua import ua
    temperature_node_id = ua.NodeId(1001, namespace_idx)
    pressure_node_id = ua.NodeId(1002, namespace_idx)

    temperature = await sensors.add_variable(temperature_node_id, "Temperature", 20.0)
    pressure = await sensors.add_variable(pressure_node_id, "Pressure", 101.3)

    # Make variables writable
    await temperature.set_writable()
    await pressure.set_writable()

    logger.info("OPC-UA Server started at opc.tcp://localhost:4840/opcua/server/")
    logger.info("Namespace index: %d", namespace_idx)
    logger.info("Variables: Temperature (ns=%d;i=1001), Pressure (ns=%d;i=1002)",
                namespace_idx, namespace_idx)

    # Run server and simulate values
    async with server:
        while True:
            await asyncio.sleep(2)

            # Simulate temperature (18-25°C)
            temp = await temperature.get_value()
            temp += random.uniform(-0.5, 0.5)
            temp = max(18.0, min(25.0, temp))
            await temperature.write_value(temp)

            # Simulate pressure (100-102 kPa)
            pres = await pressure.get_value()
            pres += random.uniform(-0.2, 0.2)
            pres = max(100.0, min(102.0, pres))
            await pressure.write_value(pres)

            logger.info("Temperature: %.2f°C, Pressure: %.2f kPa", temp, pres)

if __name__ == "__main__":
    asyncio.run(main())