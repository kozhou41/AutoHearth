"""Compatibility shim — canonical module lives in `hshelm_operator.core.log_tail`."""
import sys as _sys
import hshelm_operator.core.log_tail as _target

_sys.modules[__name__] = _target
