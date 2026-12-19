"""Compatibility shim — canonical module lives in `hshelm_operator.core.entrypoints.onegame`."""
import sys as _sys
import hshelm_operator.core.entrypoints.onegame as _target

_sys.modules[__name__] = _target
