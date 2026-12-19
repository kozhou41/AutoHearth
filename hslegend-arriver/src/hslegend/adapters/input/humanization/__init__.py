"""Compatibility shim — canonical package lives in `hshelm_operator.core.adapters.input.humanization`."""
import hshelm_operator.core.adapters.input.humanization as _target
from hshelm_operator.core.adapters.input.humanization import *  # noqa: F401,F403

def __getattr__(name: str):
    return getattr(_target, name)
