"""
Signal generators and modifiers for simulating industrial sensor data.
All generators are pure functions: f(t, current_value, params) -> value
"""
import math
import random


def sine(t: float, current: float, params: dict) -> float:
    amplitude = params.get("amplitude", 1.0)
    period = params.get("period", 60.0)
    offset = params.get("offset", 0.0)
    return offset + amplitude * math.sin(2 * math.pi * t / period)


def sawtooth(t: float, current: float, params: dict) -> float:
    min_val = params.get("min", 0.0)
    max_val = params.get("max", 1.0)
    period = params.get("period", 60.0)
    phase = (t % period) / period  # 0.0 to 1.0
    return min_val + (max_val - min_val) * phase


def triangle(t: float, current: float, params: dict) -> float:
    min_val = params.get("min", 0.0)
    max_val = params.get("max", 1.0)
    period = params.get("period", 60.0)
    phase = (t % period) / period
    # 0->0.5: ramp up, 0.5->1: ramp down
    if phase < 0.5:
        frac = phase * 2
    else:
        frac = 2 * (1 - phase)
    return min_val + (max_val - min_val) * frac


def square(t: float, current: float, params: dict) -> float:
    period = params.get("period", 60.0)
    high = params.get("high", 1.0)
    low = params.get("low", 0.0)
    phase = (t % period) / period
    return high if phase < 0.5 else low


def random_walk(t: float, current: float, params: dict) -> float:
    step_size = params.get("step_size", 0.5)
    return current + random.uniform(-step_size, step_size)


def gaussian(t: float, current: float, params: dict) -> float:
    mean = params.get("mean", 0.0)
    std = params.get("std", 1.0)
    return random.gauss(mean, std)


def counter(t: float, current: float, params: dict) -> float:
    step = params.get("step", 1)
    max_val = params.get("max", float("inf"))
    value = current + step
    if value > max_val:
        value = 0
    return value


def constant(t: float, current: float, params: dict) -> float:
    return current


GENERATORS = {
    "sine": sine,
    "sawtooth": sawtooth,
    "triangle": triangle,
    "square": square,
    "random_walk": random_walk,
    "gaussian": gaussian,
    "counter": counter,
    "constant": constant,
}


def apply_modifiers(value: float, modifiers: list[dict]) -> float:
    for mod in modifiers:
        mod_type = mod["type"]
        if mod_type == "noise":
            value += random.gauss(0, mod.get("std", 0.1))
        elif mod_type == "drift":
            # drift is handled externally via accumulated time
            pass
        elif mod_type == "clamp":
            value = max(mod.get("min", float("-inf")),
                        min(mod.get("max", float("inf")), value))
    return value


def simulate(sim_type: str, t: float, current: float,
             params: dict, modifiers: list[dict]) -> float:
    gen = GENERATORS.get(sim_type)
    if gen is None:
        raise ValueError(f"Unknown simulation type: {sim_type}")
    value = gen(t, current, params)
    return apply_modifiers(value, modifiers)
