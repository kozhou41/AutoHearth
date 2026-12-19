"""Compatibility shim — canonical module lives in `hshelm_operator.core.application.recommendation_api`."""
import sys as _sys
import hshelm_operator.core.application.recommendation_api as _target

_sys.modules[__name__] = _target
