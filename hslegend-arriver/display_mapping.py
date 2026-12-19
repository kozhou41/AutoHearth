"""Compatibility shim — canonical module lives in `hshelm_operator.viewport.display_mapping`."""
import sys as _sys
import hshelm_operator.viewport.display_mapping as _target

_sys.modules[__name__] = _target
