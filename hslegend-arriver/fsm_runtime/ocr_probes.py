"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.fsm_runtime.ocr_probes`."""
import sys as _sys
import hshelm_operator.actuator.fsm_runtime.ocr_probes as _target

_sys.modules[__name__] = _target
