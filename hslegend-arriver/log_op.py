"""Compatibility shim — canonical module lives in `hshelm_operator.perception.log_op`."""
import sys as _sys
import hshelm_operator.perception.log_op as _target

_sys.modules[__name__] = _target
