"""Compatibility shim — canonical package lives in `hshelm_operator.core.adapters.hsang`."""
import sys as _sys
import hshelm_operator.core.adapters.hsang as _target

_sys.modules[__name__] = _target
