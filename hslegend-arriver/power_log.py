"""Compatibility shim — canonical module lives in `hshelm_operator.perception.power_log`."""
import sys as _sys
import hshelm_operator.perception.power_log as _target

_sys.modules[__name__] = _target
