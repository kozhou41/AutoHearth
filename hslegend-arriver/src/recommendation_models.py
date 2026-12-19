"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.recommendation_models`."""
import sys as _sys
import hshelm_operator.actuator.recommendation_models as _target

_sys.modules[__name__] = _target
