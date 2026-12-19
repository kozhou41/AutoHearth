"""Compatibility shim — canonical module lives in `hshelm_operator.viewport.window_tracker`."""
import sys as _sys
import hshelm_operator.viewport.window_tracker as _target

_sys.modules[__name__] = _target
