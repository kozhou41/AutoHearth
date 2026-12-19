"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.legacy.hsang`."""
import sys as _sys
import hshelm_operator.core.adapters.legacy.hsang as _target

_sys.modules[__name__] = _target
