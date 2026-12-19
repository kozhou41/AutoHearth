"""Compatibility shim — canonical package lives in `hshelm_operator.actuator.constants`."""
import hshelm_operator.actuator.constants as _target
from hshelm_operator.actuator.constants import *  # noqa: F401,F403

def __getattr__(name: str):
    return getattr(_target, name)
