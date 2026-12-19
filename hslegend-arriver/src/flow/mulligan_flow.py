"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.flow.mulligan_flow`."""
import sys as _sys
import hshelm_operator.actuator.flow.mulligan_flow as _target

_sys.modules[__name__] = _target
