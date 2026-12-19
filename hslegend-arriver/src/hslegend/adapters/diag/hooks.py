"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.diag.hooks`."""
import sys as _sys
import hshelm_operator.core.adapters.diag.hooks as _target

_sys.modules[__name__] = _target
