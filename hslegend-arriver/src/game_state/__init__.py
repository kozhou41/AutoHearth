"""Compatibility shim — canonical package lives in `hshelm_operator.actuator.game_state`."""
import hshelm_operator.actuator.game_state as _target
from hshelm_operator.actuator.game_state import *  # noqa: F401,F403

def __getattr__(name: str):
    return getattr(_target, name)
