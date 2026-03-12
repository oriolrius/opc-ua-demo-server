"""Tests for process dynamics, disturbances, and dependency resolution."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from process import ProcessModel, ProcessVariable, Disturbance, make_dynamics


def test_first_order_step_response():
    """First-order system should approach gain*input with time constant."""
    dyn = make_dynamics({"dynamics": "first_order", "time_constant": 1.0, "gain": 10.0}, dt=0.1)
    # Step with u=1 for 50 steps (5 seconds, 5 time constants)
    y = 0
    for _ in range(50):
        y = dyn.step(1.0)
    assert y == pytest.approx(10.0, abs=0.1)


def test_integrator_accumulates():
    """Integrator output should grow linearly with constant input."""
    dyn = make_dynamics({"dynamics": "integrator", "gain": 1.0}, dt=0.1)
    y = 0
    for _ in range(10):
        y = dyn.step(1.0)
    assert y == pytest.approx(1.0, abs=0.15)


def test_second_order_settles():
    """Second-order system should settle near gain*input."""
    dyn = make_dynamics({
        "dynamics": "second_order",
        "natural_freq": 1.0,
        "damping": 0.7,
        "gain": 5.0,
    }, dt=0.01)
    y = 0
    for _ in range(1000):
        y = dyn.step(1.0)
    assert y == pytest.approx(5.0, abs=0.1)


def test_ou_disturbance_mean_reverts():
    """Ornstein-Uhlenbeck should stay near zero on average."""
    dist = Disturbance({"type": "ornstein_uhlenbeck", "theta": 2.0, "sigma": 1.0})
    values = []
    for _ in range(10000):
        values.append(dist.step(0.01))
    mean = sum(values) / len(values)
    assert abs(mean) < 1.0


def test_process_variable_with_setpoints():
    cfg = {
        "dynamics": "first_order",
        "time_constant": 0.5,
        "gain": 1.0,
        "setpoints": {"RUNNING": 100.0, "STOPPED": 0.0},
    }
    pv = ProcessVariable("test", cfg, dt=0.1)
    for _ in range(100):
        pv.step("RUNNING", {}, 0.1)
    assert pv.value == pytest.approx(100.0, abs=1.0)


def test_process_variable_with_input():
    cfg = {
        "dynamics": "first_order",
        "time_constant": 0.5,
        "gain": 2.0,
        "input": "source_var",
    }
    pv = ProcessVariable("test", cfg, dt=0.1)
    for _ in range(100):
        pv.step("RUNNING", {"source_var": 10.0}, 0.1)
    assert pv.value == pytest.approx(20.0, abs=1.0)


def test_process_variable_with_limits():
    cfg = {
        "dynamics": "first_order",
        "time_constant": 0.5,
        "gain": 1.0,
        "setpoints": {"RUNNING": 200.0},
        "limits": [0, 100],
    }
    pv = ProcessVariable("test", cfg, dt=0.1)
    for _ in range(100):
        pv.step("RUNNING", {}, 0.1)
    assert pv.value == 100.0


def test_process_model_topological_order():
    config = {
        "pump_speed": {
            "dynamics": "first_order",
            "time_constant": 1.0,
            "gain": 1.0,
            "setpoints": {"RUNNING": 1000.0},
        },
        "flow": {
            "dynamics": "first_order",
            "time_constant": 0.5,
            "gain": 0.05,
            "input": "pump_speed",
        },
    }
    model = ProcessModel(config, dt=0.1)
    # pump_speed should come before flow in the order
    assert model.order.index("pump_speed") < model.order.index("flow")

    for _ in range(200):
        model.step("RUNNING", 0.1)

    assert model.values["pump_speed"] == pytest.approx(1000.0, abs=5.0)
    assert model.values["flow"] == pytest.approx(50.0, abs=2.0)


def test_process_variable_base_offset():
    cfg = {
        "dynamics": "first_order",
        "time_constant": 1.0,
        "gain": 0.01,
        "input": "speed",
        "base": 25.0,
    }
    pv = ProcessVariable("temp", cfg, dt=0.1)
    for _ in range(200):
        pv.step("RUNNING", {"speed": 1000.0}, 0.1)
    # Should settle at base + gain*input = 25 + 0.01*1000 = 35
    assert pv.value == pytest.approx(35.0, abs=1.0)
