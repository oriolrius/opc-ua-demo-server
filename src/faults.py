"""
Layer 6: Fault injection.

Injects realistic fault scenarios into sensor readings:
- growing_bias:  slowly drifting calibration error
- stuck_at:      sensor frozen at a fixed value
- dropout:       intermittent loss of signal (holds last good value)
- spike:         random transient spikes (electrical interference)
"""
import random


class Fault:
    def __init__(self, config: dict):
        self.name = config["name"]
        self.target = config["target"]  # node name
        self.type = config["type"]
        self.trigger_after = config.get("trigger_after", 0)
        self.duration = config.get("duration", float("inf"))
        self.active = False
        self._start_time: float | None = None
        self._accumulated = 0.0
        self._last_good: float | None = None

        # Type-specific parameters
        self.rate_per_hour = config.get("rate_per_hour", 0)
        self.stuck_value = config.get("value", 0)
        self.probability = config.get("probability", 0)
        self.magnitude = config.get("magnitude", 0)

    def apply(self, value: float, t: float, dt: float) -> float:
        # Activation / deactivation
        if not self.active and t >= self.trigger_after:
            self.active = True
            self._start_time = t
            self._accumulated = 0.0

        if self.active and self._start_time is not None:
            if t - self._start_time >= self.duration:
                self.active = False
                self._accumulated = 0.0

        if not self.active:
            self._last_good = value
            return value

        if self.type == "growing_bias":
            self._accumulated += self.rate_per_hour * dt / 3600
            return value + self._accumulated

        if self.type == "stuck_at":
            return self.stuck_value

        if self.type == "dropout":
            if random.random() < self.probability:
                return self._last_good if self._last_good is not None else value
            self._last_good = value
            return value

        if self.type == "spike":
            if random.random() < self.probability:
                return value + random.choice([-1, 1]) * self.magnitude
            return value

        return value


class FaultInjector:
    """Manages all configured fault scenarios."""

    def __init__(self, config: list[dict] | None):
        self.faults: dict[str, list[Fault]] = {}
        for fault_cfg in (config or []):
            fault = Fault(fault_cfg)
            self.faults.setdefault(fault.target, []).append(fault)

    def apply(self, node_name: str, value: float, t: float, dt: float) -> float:
        for fault in self.faults.get(node_name, []):
            value = fault.apply(value, t, dt)
        return value
