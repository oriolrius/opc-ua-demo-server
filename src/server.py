"""
Simple OPC-UA Server
Provides two variables: temperature and pressure with simulated values
"""
import asyncio
import logging
import random

import click
from asyncua import Server, ua

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


def setup_logging(level: str, log_file: str | None = None):
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_file:
        handlers.append(logging.FileHandler(log_file))
    logging.basicConfig(level=getattr(logging, level), format=LOG_FORMAT, handlers=handlers)


async def run_server(host: str, port: int, interval: float):
    logger = logging.getLogger("opcua-server")
    endpoint = f"opc.tcp://{host}:{port}/opcua/server/"

    server = Server()
    await server.init()
    server.set_endpoint(endpoint)

    namespace_idx = await server.register_namespace("http://opcua-demo-server.example.com")

    sensors = await server.nodes.objects.add_object(namespace_idx, "Sensors")
    temperature = await sensors.add_variable(ua.NodeId(1001, namespace_idx), "Temperature", 20.0)
    pressure = await sensors.add_variable(ua.NodeId(1002, namespace_idx), "Pressure", 101.3)
    await temperature.set_writable()
    await pressure.set_writable()

    logger.info("OPC-UA Server started at %s", endpoint)
    logger.info("Namespace index: %d", namespace_idx)
    logger.info("Variables: Temperature (ns=%d;i=1001), Pressure (ns=%d;i=1002)",
                namespace_idx, namespace_idx)

    async with server:
        while True:
            await asyncio.sleep(interval)

            temp = await temperature.get_value()
            temp += random.uniform(-0.5, 0.5)
            temp = max(18.0, min(25.0, temp))
            await temperature.write_value(temp)

            pres = await pressure.get_value()
            pres += random.uniform(-0.2, 0.2)
            pres = max(100.0, min(102.0, pres))
            await pressure.write_value(pres)

            logger.info("Temperature: %.2f C, Pressure: %.2f kPa", temp, pres)


@click.command()
@click.option("--host", default="0.0.0.0", show_default=True, help="Bind address.")
@click.option("--port", default=4840, show_default=True, help="Listen port.")
@click.option("--log-level", default="INFO", show_default=True,
              type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
              help="Logging level.")
@click.option("--log-file", default=None, type=click.Path(), help="Also write logs to this file.")
@click.option("--interval", default=2.0, show_default=True, help="Simulation update interval in seconds.")
def main(host: str, port: int, log_level: str, log_file: str | None, interval: float):
    """OPC-UA demo server with simulated temperature and pressure sensors."""
    setup_logging(log_level.upper(), log_file)
    asyncio.run(run_server(host, port, interval))


if __name__ == "__main__":
    main()
