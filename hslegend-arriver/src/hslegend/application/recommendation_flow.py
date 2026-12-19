"""Compatibility shim — canonical module lives in `hshelm_operator.core.application.recommendation_flow`."""
import sys as _sys
import hshelm_operator.core.application.recommendation_flow as _target

_sys.modules[__name__] = _target
