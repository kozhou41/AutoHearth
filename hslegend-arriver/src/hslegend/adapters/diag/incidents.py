"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.diag.incidents`."""
import sys as _sys
import hshelm_operator.core.adapters.diag.incidents as _target

_sys.modules[__name__] = _target
