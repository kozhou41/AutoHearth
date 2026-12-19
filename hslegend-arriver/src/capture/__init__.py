"""Compatibility shim — canonical package lives in `hshelm_operator.viewport.capture`."""
import hshelm_operator.viewport.capture as _target
from hshelm_operator.viewport.capture import *  # noqa: F401,F403

def __getattr__(name: str):
    return getattr(_target, name)
