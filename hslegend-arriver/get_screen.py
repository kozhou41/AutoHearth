"""Compatibility shim — canonical module lives in `hshelm_operator.viewport.get_screen`."""
import sys as _sys
import hshelm_operator.viewport.get_screen as _target

_sys.modules[__name__] = _target
