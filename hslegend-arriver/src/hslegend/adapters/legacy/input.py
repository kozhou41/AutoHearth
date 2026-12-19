"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.legacy.input`."""
import sys as _sys
import hshelm_operator.core.adapters.legacy.input as _target

_sys.modules[__name__] = _target
