"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.recommendation_config`."""
import sys as _sys
import hshelm_operator.actuator.recommendation_config as _target

_sys.modules[__name__] = _target
