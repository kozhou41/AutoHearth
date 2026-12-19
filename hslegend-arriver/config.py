"""Compatibility shim — canonical module lives in `hshelm_operator.perception.config`."""
import sys as _sys
import hshelm_operator.perception.config as _target

_sys.modules[__name__] = _target
