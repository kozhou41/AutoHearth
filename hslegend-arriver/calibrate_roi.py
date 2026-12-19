"""Compatibility shim — canonical module lives in `hshelm_operator.viewport.calibrate_roi`."""
import sys as _sys
import hshelm_operator.viewport.calibrate_roi as _target

_sys.modules[__name__] = _target
