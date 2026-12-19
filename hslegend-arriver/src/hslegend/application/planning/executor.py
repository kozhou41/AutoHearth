"""Compatibility shim — canonical module lives in `hshelm_operator.core.application.planning.executor`."""
import sys as _sys
import hshelm_operator.core.application.planning.executor as _target

_sys.modules[__name__] = _target
