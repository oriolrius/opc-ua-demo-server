"""Tests for simulation signal generators and modifiers."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from simulation import simulate, GENERATORS


def test_all_generators_registered():
    expected = {"sine", "sawtooth", "triangle", "square",
                "random_walk", "gaussian", "counter", "constant"}
    assert set(GENERATORS.keys()) == expected


def test_sine_at_known_points():
    # t=0 -> sin(0) = 0, so value = offset
    assert simulate("sine", 0, 0, {"amplitude": 5, "period": 60, "offset": 10}, []) == pytest.approx(10.0)
    # t=period/4 -> sin(pi/2) = 1, so value = offset + amplitude
    assert simulate("sine", 15, 0, {"amplitude": 5, "period": 60, "offset": 10}, []) == pytest.approx(15.0)


def test_sawtooth_ramps():
    params = {"min": 0, "max": 100, "period": 10}
    assert simulate("sawtooth", 0, 0, params, []) == pytest.approx(0.0)
    assert simulate("sawtooth", 5, 0, params, []) == pytest.approx(50.0)
    assert simulate("sawtooth", 10, 0, params, []) == pytest.approx(0.0)  # wraps


def test_triangle_up_and_down():
    params = {"min": 0, "max": 100, "period": 10}
    assert simulate("triangle", 0, 0, params, []) == pytest.approx(0.0)
    assert simulate("triangle", 2.5, 0, params, []) == pytest.approx(50.0)
    assert simulate("triangle", 5, 0, params, []) == pytest.approx(100.0)
    assert simulate("triangle", 7.5, 0, params, []) == pytest.approx(50.0)


def test_square_high_low():
    params = {"period": 10, "high": 1.0, "low": 0.0}
    assert simulate("square", 0, 0, params, []) == 1.0
    assert simulate("square", 4.9, 0, params, []) == 1.0
    assert simulate("square", 5.0, 0, params, []) == 0.0
    assert simulate("square", 9.9, 0, params, []) == 0.0


def test_random_walk_stays_near():
    value = 50.0
    for _ in range(100):
        value = simulate("random_walk", 0, value, {"step_size": 0.1}, [])
    assert 40 < value < 60


def test_gaussian_has_expected_mean():
    values = [simulate("gaussian", 0, 0, {"mean": 100, "std": 1}, []) for _ in range(1000)]
    mean = sum(values) / len(values)
    assert mean == pytest.approx(100.0, abs=1.0)


def test_counter_increments():
    assert simulate("counter", 0, 0, {"step": 1, "max": 10}, []) == 1
    assert simulate("counter", 0, 9, {"step": 1, "max": 10}, []) == 10
    assert simulate("counter", 0, 10, {"step": 1, "max": 10}, []) == 0  # wraps


def test_constant_unchanged():
    assert simulate("constant", 0, 42.0, {}, []) == 42.0
    assert simulate("constant", 999, 42.0, {}, []) == 42.0


def test_clamp_modifier():
    value = simulate("constant", 0, 200.0, {}, [{"type": "clamp", "min": 0, "max": 100}])
    assert value == 100.0
    value = simulate("constant", 0, -5.0, {}, [{"type": "clamp", "min": 0, "max": 100}])
    assert value == 0.0


def test_noise_modifier_adds_variation():
    values = set()
    for _ in range(20):
        v = simulate("constant", 0, 50.0, {}, [{"type": "noise", "std": 1.0}])
        values.add(round(v, 4))
    assert len(values) > 1  # values should differ due to noise


def test_unknown_type_raises():
    with pytest.raises(ValueError, match="Unknown simulation type"):
        simulate("nonexistent", 0, 0, {}, [])
