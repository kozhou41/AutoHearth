"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.diag.codes`."""
import sys as _sys
import hshelm_operator.core.adapters.diag.codes as _target

_sys.modules[__name__] = _target
