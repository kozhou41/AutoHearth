"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.constants.constants`."""
import sys as _sys
import hshelm_operator.actuator.constants.constants as _target

_sys.modules[__name__] = _target
