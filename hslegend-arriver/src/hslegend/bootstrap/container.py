"""Compatibility shim — canonical module lives in `hshelm_operator.core.bootstrap.container`."""
import sys as _sys
import hshelm_operator.core.bootstrap.container as _target

_sys.modules[__name__] = _target
