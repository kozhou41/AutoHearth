"""Compatibility shim — canonical package lives in `hshelm_operator.core.adapters.platform`."""
import hshelm_operator.core.adapters.platform as _target
from hshelm_operator.core.adapters.platform import *  # noqa: F401,F403

def __getattr__(name: str):
    return getattr(_target, name)
