"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.manual_controller`."""
import sys as _sys
import hshelm_operator.actuator.manual_controller as _target

_sys.modules[__name__] = _target
