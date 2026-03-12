"""Tests for the sensor model layer."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from sensors import SensorModel


def test_passthrough_no_config():
    sensor = SensorModel(None)
    assert sensor.apply(42.0) == 42.0


def test_noise_adds_variation():
    sensor = SensorModel({"noise_std": 1.0})
    values = {sensor.apply(50.0) for _ in range(50)}
    assert len(values) > 1


def test_quantization():
    sensor = SensorModel({"quantization": 0.5})
    assert sensor.apply(1.3) == pytest.approx(1.5)
    assert sensor.apply(1.1) == pytest.approx(1.0)
    assert sensor.apply(2.0) == pytest.approx(2.0)


def test_clamp():
    sensor = SensorModel({"clamp": [0, 100]})
    assert sensor.apply(150.0) == 100.0
    assert sensor.apply(-10.0) == 0.0
    assert sensor.apply(50.0) == 50.0


def test_deadband():
    sensor = SensorModel({"deadband": 1.0})
    assert sensor.apply(50.0) == 50.0
    assert sensor.apply(50.3) == 50.0  # within deadband
    assert sensor.apply(51.5) == 51.5  # exceeds deadband


def test_combined_sensor_model():
    sensor = SensorModel({
        "noise_std": 0.0,
        "quantization": 1.0,
        "clamp": [0, 100],
    })
    assert sensor.apply(50.4) == 50.0
    assert sensor.apply(99.6) == 100.0
    assert sensor.apply(105.0) == 100.0
