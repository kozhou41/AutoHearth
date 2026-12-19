"""Compatibility shim — canonical module lives in `hshelm_operator.viewport.hs_window`."""
import sys as _sys
import hshelm_operator.viewport.hs_window as _target

_sys.modules[__name__] = _target
