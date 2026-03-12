"""Tests for the machine state FSM."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from machine import MachineStateFSM

MACHINE_CONFIG = {
    "initial_state": "STOPPED",
    "states": {
        "STOPPED": {"duration": 5.0, "next": "STARTING"},
        "STARTING": {"duration": 3.0, "next": "RUNNING"},
        "RUNNING": {"duration": 10.0, "next": "STOPPING"},
        "STOPPING": {"duration": 2.0, "next": "STOPPED"},
        "FAULT": {"duration": 5.0, "next": "STOPPED"},
    },
}


def test_initial_state():
    fsm = MachineStateFSM(MACHINE_CONFIG)
    assert fsm.state == "STOPPED"


def test_stays_in_state_before_duration():
    fsm = MachineStateFSM(MACHINE_CONFIG)
    for _ in range(40):
        fsm.step(0.1)
    assert fsm.state == "STOPPED"


def test_transitions_after_duration():
    fsm = MachineStateFSM(MACHINE_CONFIG)
    for _ in range(51):
        fsm.step(0.1)
    assert fsm.state == "STARTING"


def test_full_cycle():
    fsm = MachineStateFSM(MACHINE_CONFIG)
    # STOPPED(5) -> STARTING(3) -> RUNNING(10) -> STOPPING(2) -> STOPPED
    for _ in range(210):
        fsm.step(0.1)
    assert fsm.state == "STOPPED"


def test_force_state():
    fsm = MachineStateFSM(MACHINE_CONFIG)
    fsm.force_state("FAULT")
    assert fsm.state == "FAULT"
    assert fsm.time_in_state == 0.0
