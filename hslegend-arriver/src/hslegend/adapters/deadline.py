"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.deadline`."""
import sys as _sys
import hshelm_operator.core.adapters.deadline as _target

_sys.modules[__name__] = _target
