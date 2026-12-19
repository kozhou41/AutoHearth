"""Compatibility shim — canonical module lives in `hshelm_operator.perception.json_op`."""
import sys as _sys
import hshelm_operator.perception.json_op as _target

_sys.modules[__name__] = _target
