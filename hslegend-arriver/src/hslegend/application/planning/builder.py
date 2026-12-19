"""Compatibility shim — canonical module lives in `hshelm_operator.core.application.planning.builder`."""
import sys as _sys
import hshelm_operator.core.application.planning.builder as _target

_sys.modules[__name__] = _target
