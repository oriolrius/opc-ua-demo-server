"""
Layer 2 & 4: Process dynamics and stochastic disturbances.

Uses python-control for physically-grounded transfer functions
(first-order lags, second-order oscillations, integrators) and
Euler-Maruyama discretisation of Ornstein-Uhlenbeck SDEs for
realistic colored noise / drift.

Variables are topologically sorted so that dependencies are
always resolved before dependents (e.g., pump_speed before inlet_flow).
"""
import math
import random

import control as ct
import numpy as np


# ---------------------------------------------------------------------------
# Dynamics: thin wrapper around python-control discrete state-space
# ---------------------------------------------------------------------------

class Dynamics:
    """Discrete state-space system created from a continuous transfer function."""

    def __init__(self, sys_continuous, dt: float):
        sys_d = ct.c2d(sys_continuous, dt)
        ss = ct.ss(sys_d)
        self.A = np.array(ss.A)
        self.B = np.array(ss.B)
        self.C = np.array(ss.C)
        self.D = np.array(ss.D)
        self.x = np.zeros((ss.nstates, 1))

    def step(self, u: float) -> float:
        u_arr = np.array([[u]])
        y = float((self.C @ self.x + self.D @ u_arr)[0, 0])
        self.x = self.A @ self.x + self.B @ u_arr
        return y

    def reset(self, output_value: float):
        """Set internal state so that output ≈ output_value with u=0."""
        self.x = np.zeros_like(self.x)
        if self.C[0, 0] != 0:
            self.x[0, 0] = output_value / self.C[0, 0]


def make_dynamics(config: dict, dt: float) -> Dynamics:
    kind = config.get("dynamics", "first_order")
    gain = config.get("gain", 1.0)

    if kind == "first_order":
        tau = config.get("time_constant", 1.0)
        sys_c = ct.tf([gain], [tau, 1])
    elif kind == "second_order":
        wn = config.get("natural_freq", 1.0) * 2 * math.pi
        zeta = config.get("damping", 0.7)
        sys_c = ct.tf([gain * wn**2], [1, 2 * zeta * wn, wn**2])
    elif kind == "integrator":
        sys_c = ct.tf([gain], [1, 0])
    else:
        raise ValueError(f"Unknown dynamics type: {kind}")

    return Dynamics(sys_c, dt)


# ---------------------------------------------------------------------------
# Stochastic disturbances
# ---------------------------------------------------------------------------

class Disturbance:
    """Additive stochastic disturbance (white noise or Ornstein-Uhlenbeck)."""

    def __init__(self, config: dict | None):
        if config is None:
            self._type = "none"
            return
        self._type = config.get("type", "white")
        self.sigma = config.get("sigma", 0.0)
        self.theta = config.get("theta", 1.0)
        self.value = 0.0

    def step(self, dt: float) -> float:
        if self._type == "none" or self.sigma == 0:
            return 0.0
        if self._type == "white":
            return random.gauss(0, self.sigma)
        if self._type == "ornstein_uhlenbeck":
            # Euler-Maruyama: dx = -θ·x·dt + σ·dW
            dW = random.gauss(0, math.sqrt(dt))
            self.value += -self.theta * self.value * dt + self.sigma * dW
            return self.value
        return 0.0


# ---------------------------------------------------------------------------
# Single process variable
# ---------------------------------------------------------------------------

class ProcessVariable:
    def __init__(self, name: str, config: dict, dt: float):
        self.name = name
        self.config = config
        self.dynamics = make_dynamics(config, dt)
        self.disturbance = Disturbance(config.get("disturbance"))
        self.base = config.get("base", 0.0)
        self.limits = config.get("limits")
        self.setpoints = config.get("setpoints")
        self.input_name = config.get("input")
        self.inputs = config.get("inputs")
        self.value = config.get("initial", 0.0)

        # Initialise dynamics state to match initial value
        if self.value != 0.0:
            self.dynamics.reset(self.value - self.base)

    def _get_input(self, machine_state: str, process_values: dict) -> float:
        if self.setpoints is not None:
            return self.setpoints.get(machine_state, 0.0)
        if self.input_name is not None:
            return process_values.get(self.input_name, 0.0)
        if self.inputs is not None:
            return sum(
                inp.get("gain", 1.0) * process_values.get(inp["source"], 0.0)
                for inp in self.inputs
            )
        return 0.0

    def step(self, machine_state: str, process_values: dict, dt: float) -> float:
        u = self._get_input(machine_state, process_values)
        y = self.dynamics.step(u) + self.base
        y += self.disturbance.step(dt)

        if self.limits:
            y = max(self.limits[0], min(self.limits[1], y))
            # Anti-windup for integrators
            if self.config.get("dynamics") == "integrator":
                self.dynamics.reset(y - self.base)

        self.value = y
        return y


# ---------------------------------------------------------------------------
# Dependency resolution (topological sort)
# ---------------------------------------------------------------------------

def _topological_sort(process_config: dict) -> list[str]:
    deps: dict[str, set[str]] = {}
    for name, cfg in process_config.items():
        d: set[str] = set()
        if "input" in cfg:
            d.add(cfg["input"])
        if "inputs" in cfg:
            for inp in cfg["inputs"]:
                d.add(inp["source"])
        deps[name] = d

    order: list[str] = []
    remaining = dict(deps)
    while remaining:
        ready = [n for n, d in remaining.items()
                 if not (d & set(remaining.keys()))]
        if not ready:
            raise ValueError(f"Circular dependency: {list(remaining.keys())}")
        for n in sorted(ready):
            order.append(n)
            del remaining[n]
    return order


# ---------------------------------------------------------------------------
# Composite process model
# ---------------------------------------------------------------------------

class ProcessModel:
    """All process variables, stepped in dependency order."""

    def __init__(self, config: dict, dt: float):
        self.order = _topological_sort(config)
        self.variables = {
            name: ProcessVariable(name, config[name], dt)
            for name in self.order
        }
        self.values = {name: var.value for name, var in self.variables.items()}

    def step(self, machine_state: str, dt: float) -> dict[str, float]:
        for name in self.order:
            self.values[name] = self.variables[name].step(
                machine_state, self.values, dt
            )
        return dict(self.values)
