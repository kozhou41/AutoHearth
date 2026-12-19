"""Compatibility shim — canonical module lives in `hshelm_strategies.hsbox.box_api.fields`."""
import sys as _sys
import hshelm_strategies.hsbox.box_api.fields as _target

_sys.modules[__name__] = _target
