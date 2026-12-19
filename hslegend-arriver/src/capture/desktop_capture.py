"""Compatibility shim — canonical module lives in `hshelm_operator.viewport.capture.desktop_capture`."""
import sys as _sys
import hshelm_operator.viewport.capture.desktop_capture as _target

_sys.modules[__name__] = _target
