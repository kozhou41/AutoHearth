"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.input.humanization.time_budget`."""
import sys as _sys
import hshelm_operator.core.adapters.input.humanization.time_budget as _target

_sys.modules[__name__] = _target
