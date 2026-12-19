"""Compatibility shim — canonical module lives in `hshelm_operator.core.bootstrap.native`."""
import sys as _sys
import hshelm_operator.core.bootstrap.native as _target

_sys.modules[__name__] = _target
