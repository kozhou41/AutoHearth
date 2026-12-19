"""Compatibility shim — canonical module lives in `hshelm_operator.core.application.use_cases.mulligan`."""
import sys as _sys
import hshelm_operator.core.application.use_cases.mulligan as _target

_sys.modules[__name__] = _target
