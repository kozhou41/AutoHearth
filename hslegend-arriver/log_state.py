"""Compatibility shim — canonical module lives in `hshelm_operator.perception.log_state`."""
import sys as _sys
import hshelm_operator.perception.log_state as _target

_sys.modules[__name__] = _target
