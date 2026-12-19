"""Compatibility shim — canonical module lives in `hshelm_operator.perception.hs_logging`."""
import sys as _sys
import hshelm_operator.perception.hs_logging as _target

_sys.modules[__name__] = _target
