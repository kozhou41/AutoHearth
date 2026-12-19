"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.input.humanization.idle`."""
import sys as _sys
import hshelm_operator.core.adapters.input.humanization.idle as _target

_sys.modules[__name__] = _target
