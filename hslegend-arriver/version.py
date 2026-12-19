"""Compatibility shim — canonical module lives in `hshelm_operator.perception.version`."""
import sys as _sys
import hshelm_operator.perception.version as _target

_sys.modules[__name__] = _target
