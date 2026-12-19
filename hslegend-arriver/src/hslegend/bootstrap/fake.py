"""Compatibility shim — canonical module lives in `hshelm_operator.core.bootstrap.fake`."""
import sys as _sys
import hshelm_operator.core.bootstrap.fake as _target

_sys.modules[__name__] = _target
