"""Compatibility shim — canonical module lives in `hshelm_strategies.hsbox.ocr.stable_reader`."""
import sys as _sys
import hshelm_strategies.hsbox.ocr.stable_reader as _target

_sys.modules[__name__] = _target
