"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.input.humanization.pacing`."""
import sys as _sys
import hshelm_operator.core.adapters.input.humanization.pacing as _target

_sys.modules[__name__] = _target
