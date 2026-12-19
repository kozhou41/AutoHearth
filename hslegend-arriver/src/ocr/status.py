"""Compatibility shim — canonical module lives in `hshelm_strategies.hsbox.ocr.status`."""
import sys as _sys
import hshelm_strategies.hsbox.ocr.status as _target

_sys.modules[__name__] = _target
