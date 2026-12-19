"""Compatibility shim — canonical module lives in `hshelm_operator.core.application.planning.validator`."""
import sys as _sys
import hshelm_operator.core.application.planning.validator as _target

_sys.modules[__name__] = _target
