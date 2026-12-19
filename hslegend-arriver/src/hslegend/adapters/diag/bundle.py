"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.diag.bundle`."""
import sys as _sys
import hshelm_operator.core.adapters.diag.bundle as _target

_sys.modules[__name__] = _target
