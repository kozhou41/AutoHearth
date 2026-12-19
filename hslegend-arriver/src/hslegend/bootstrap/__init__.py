"""Compatibility shim — canonical package lives in `hshelm_operator.core.bootstrap`."""
import hshelm_operator.core.bootstrap as _target
from hshelm_operator.core.bootstrap import *  # noqa: F401,F403

def __getattr__(name: str):
    return getattr(_target, name)
