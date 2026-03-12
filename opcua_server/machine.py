"""
Layer 1: Operating modes — finite state machine.

States like STOPPED, STARTING, RUNNING, STOPPING, FAULT cycle automatically
with configurable durations. All process dynamics depend on the current state.
"""
import logging

logger = logging.getLogger("opcua-server.machine")


class MachineStateFSM:
    def __init__(self, config: dict):
        self.states_config = config["states"]
        self.current_state = config.get("initial_state", "STOPPED")
        self.time_in_state = 0.0

    @property
    def state(self) -> str:
        return self.current_state

    def step(self, dt: float):
        self.time_in_state += dt
        state_cfg = self.states_config.get(self.current_state, {})
        duration = state_cfg.get("duration")
        if duration and self.time_in_state >= duration:
            next_state = state_cfg.get("next")
            if next_state and next_state in self.states_config:
                logger.info("State transition: %s -> %s", self.current_state, next_state)
                self.current_state = next_state
                self.time_in_state = 0.0

    def force_state(self, state: str):
        if state in self.states_config:
            logger.info("Forced state: %s -> %s", self.current_state, state)
            self.current_state = state
            self.time_in_state = 0.0
