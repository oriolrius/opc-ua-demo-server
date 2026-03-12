"""Tests for fault injection."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from faults import Fault, FaultInjector


def test_growing_bias_before_trigger():
    fault = Fault({
        "name": "test", "target": "X", "type": "growing_bias",
        "rate_per_hour": 3600, "trigger_after": 10, "duration": 100,
    })
    result = fault.apply(50.0, t=5.0, dt=1.0)
    assert result == 50.0  # not yet triggered


def test_growing_bias_accumulates():
    fault = Fault({
        "name": "test", "target": "X", "type": "growing_bias",
        "rate_per_hour": 3600, "trigger_after": 0, "duration": 100,
    })
    # rate_per_hour=3600 means 1.0 per second
    result = fault.apply(50.0, t=1.0, dt=1.0)
    assert result == pytest.approx(51.0)
    result = fault.apply(50.0, t=2.0, dt=1.0)
    assert result == pytest.approx(52.0)


def test_growing_bias_deactivates():
    fault = Fault({
        "name": "test", "target": "X", "type": "growing_bias",
        "rate_per_hour": 3600, "trigger_after": 0, "duration": 2,
    })
    fault.apply(50.0, t=0.5, dt=1.0)
    fault.apply(50.0, t=1.5, dt=1.0)
    result = fault.apply(50.0, t=3.0, dt=1.0)
    assert result == 50.0  # deactivated, bias reset


def test_stuck_at():
    fault = Fault({
        "name": "test", "target": "X", "type": "stuck_at",
        "value": 23.5, "trigger_after": 0, "duration": 100,
    })
    assert fault.apply(99.0, t=1.0, dt=1.0) == 23.5


def test_spike_probability():
    fault = Fault({
        "name": "test", "target": "X", "type": "spike",
        "probability": 1.0, "magnitude": 10.0,
        "trigger_after": 0, "duration": 100,
    })
    result = fault.apply(50.0, t=1.0, dt=1.0)
    assert result in (60.0, 40.0)


def test_fault_injector_applies_to_target():
    injector = FaultInjector([{
        "name": "test", "target": "NodeA", "type": "stuck_at",
        "value": 0.0, "trigger_after": 0, "duration": 100,
    }])
    assert injector.apply("NodeA", 50.0, t=1.0, dt=1.0) == 0.0
    assert injector.apply("NodeB", 50.0, t=1.0, dt=1.0) == 50.0  # unaffected
