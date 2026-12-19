"""Compatibility shim — canonical module lives in `hshelm_operator.perception.merged_log`."""
import sys as _sys
import hshelm_operator.perception.merged_log as _target

_sys.modules[__name__] = _target
