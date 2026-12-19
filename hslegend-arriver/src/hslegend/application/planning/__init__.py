"""Compatibility shim — canonical package lives in `hshelm_operator.core.application.planning`."""
import hshelm_operator.core.application.planning as _target
from hshelm_operator.core.application.planning import *  # noqa: F401,F403

def __getattr__(name: str):
    return getattr(_target, name)
