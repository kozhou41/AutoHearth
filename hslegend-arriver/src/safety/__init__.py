"""Compatibility shim — canonical package lives in `hshelm_operator.guardian.safety`."""
import hshelm_operator.guardian.safety as _target
from hshelm_operator.guardian.safety import *  # noqa: F401,F403

def __getattr__(name: str):
    return getattr(_target, name)
