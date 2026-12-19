"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.legacy.strategy_planner`."""
import sys as _sys
import hshelm_operator.core.adapters.legacy.strategy_planner as _target

_sys.modules[__name__] = _target
