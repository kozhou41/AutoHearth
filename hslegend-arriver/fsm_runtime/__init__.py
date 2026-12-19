"""Compatibility shim — canonical package lives in `hshelm_operator.actuator.fsm_runtime`."""
import hshelm_operator.actuator.fsm_runtime as _target
from hshelm_operator.actuator.fsm_runtime import *  # noqa: F401,F403

def __getattr__(name: str):
    return getattr(_target, name)
