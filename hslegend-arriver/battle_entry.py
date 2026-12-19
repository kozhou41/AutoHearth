"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.battle_entry`."""
import sys as _sys
import hshelm_operator.actuator.battle_entry as _target

_sys.modules[__name__] = _target
