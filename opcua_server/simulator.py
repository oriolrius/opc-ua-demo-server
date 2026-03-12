"""
Plant simulator — orchestrates all 6 layers.

plant state → actuators/disturbances → dynamic model → ideal variables
→ sensor model → fault injection → OPC UA tags

Physics runs at physics_dt (fast), sensor emission at publish_dt (slower).
"""
import logging
from typing import Any

from .machine import MachineStateFSM
from .process import ProcessModel
from .sensors import SensorModel
from .faults import FaultInjector

logger = logging.getLogger("opcua-server.simulator")


def _node_key(node_cfg: dict) -> str:
    """Build the unique key for a node: folder/name."""
    folder = node_cfg.get("folder", "Plant")
    return f"{folder}/{node_cfg['name']}"


class PlantSimulator:
    def __init__(self, config: dict):
        timing = config.get("timing", {})
        self.physics_dt = timing.get("physics_dt", 0.1)
        self.publish_dt = timing.get("publish_dt", 1.0)

        # Layer 1: operating modes
        self.machine = MachineStateFSM(config["machine"])

        # Layer 2 + 4: process dynamics + stochastic disturbances
        self.process = ProcessModel(config["process"], self.physics_dt)

        # Layer 3: sensor models (keyed by folder/name)
        self.sensors: dict[str, SensorModel] = {}
        for node_cfg in config.get("nodes", []):
            sensor_cfg = node_cfg.get("sensor")
            if sensor_cfg:
                self.sensors[_node_key(node_cfg)] = SensorModel(sensor_cfg, self.publish_dt)

        # Layer 6: fault injection (targets use folder/name paths)
        self.faults = FaultInjector(config.get("faults"))

        # Alarm thresholds
        self.alarms_config = config.get("alarms", [])

        # Node definitions for output mapping
        self.node_configs = config.get("nodes", [])

        self.elapsed = 0.0

    def step(self) -> dict[str, Any]:
        """Advance physics by publish_dt and return sensor readings."""
        n_steps = max(1, int(self.publish_dt / self.physics_dt))
        for _ in range(n_steps):
            self.machine.step(self.physics_dt)
            self.process.step(self.machine.state, self.physics_dt)
            self.elapsed += self.physics_dt

        return self._emit_values()

    def _emit_values(self) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for node_cfg in self.node_configs:
            key = _node_key(node_cfg)
            source = node_cfg.get("source", "")

            if source == "$machine_state":
                values[key] = self.machine.state
            elif source == "$quality_flag":
                values[key] = self._compute_quality()
            elif source == "$alarm_code":
                values[key] = self._compute_alarm_code()
            elif source in self.process.values:
                raw = self.process.values[source]
                # Layer 3: sensor model
                sensor = self.sensors.get(key)
                if sensor:
                    raw = sensor.apply(raw)
                # Layer 6: fault injection
                raw = self.faults.apply(key, raw, self.elapsed, self.publish_dt)
                values[key] = raw
            else:
                logger.warning("Unknown source '%s' for node '%s'", source, key)

        return values

    def _compute_alarm_code(self) -> int:
        code = 0
        pv = self.process.values
        for alarm in self.alarms_config:
            source_val = pv.get(alarm["source"], 0)
            threshold = alarm["threshold"]
            condition = alarm.get("condition", ">")
            triggered = (
                (condition == ">" and source_val > threshold) or
                (condition == "<" and source_val < threshold) or
                (condition == ">=" and source_val >= threshold) or
                (condition == "<=" and source_val <= threshold)
            )
            if triggered:
                code |= alarm["code"]

        if self.machine.state == "FAULT":
            code |= 16
        return code

    def _compute_quality(self) -> bool:
        return (
            self.machine.state == "RUNNING"
            and self._compute_alarm_code() == 0
        )
