"""Compatibility shim — canonical module lives in `hshelm_operator.viewport.screen_regions`."""
import sys as _sys
import hshelm_operator.viewport.screen_regions as _target

_sys.modules[__name__] = _target
