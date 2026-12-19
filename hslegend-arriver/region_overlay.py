"""Compatibility shim — canonical module lives in `hshelm_operator.viewport.region_overlay`."""
import sys as _sys
import hshelm_operator.viewport.region_overlay as _target

_sys.modules[__name__] = _target
