"""Compatibility shim — canonical module lives in `hshelm_operator.perception.strategy_entity`."""
import sys as _sys
import hshelm_operator.perception.strategy_entity as _target

_sys.modules[__name__] = _target
