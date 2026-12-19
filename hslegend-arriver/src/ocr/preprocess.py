"""Compatibility shim — canonical module lives in `hshelm_strategies.hsbox.ocr.preprocess`."""
import sys as _sys
import hshelm_strategies.hsbox.ocr.preprocess as _target

_sys.modules[__name__] = _target
