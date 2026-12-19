"""Compatibility shim — canonical module lives in `hshelm_operator.perception.strategy`."""
import sys as _sys
import hshelm_operator.perception.strategy as _target

_sys.modules[__name__] = _target
