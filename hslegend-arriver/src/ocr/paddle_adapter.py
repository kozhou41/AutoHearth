"""Compatibility shim — canonical module lives in `hshelm_strategies.hsbox.ocr.paddle_adapter`."""
import sys as _sys
import hshelm_strategies.hsbox.ocr.paddle_adapter as _target

_sys.modules[__name__] = _target
