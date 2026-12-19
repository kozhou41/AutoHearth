"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.fsm_action`."""
import sys as _sys
import hshelm_operator.actuator.fsm_action as _target

_sys.modules[__name__] = _target
