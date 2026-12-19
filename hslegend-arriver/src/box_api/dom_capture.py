"""Compatibility shim — canonical module lives in `hshelm_strategies.hsbox.box_api.dom_capture`."""
import sys as _sys
import hshelm_strategies.hsbox.box_api.dom_capture as _target

_sys.modules[__name__] = _target
