"""Compatibility shim — canonical module lives in `hshelm_operator.core.application.recommendation`."""
import sys as _sys
import hshelm_operator.core.application.recommendation as _target

_sys.modules[__name__] = _target
