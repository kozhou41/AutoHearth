"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.click_driver`."""
import sys as _sys
import hshelm_operator.actuator.click_driver as _target

_sys.modules[__name__] = _target
