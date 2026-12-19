"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.fsm_runtime.rank_stop`."""
import sys as _sys
import hshelm_operator.actuator.fsm_runtime.rank_stop as _target

_sys.modules[__name__] = _target
