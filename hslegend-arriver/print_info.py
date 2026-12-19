"""Compatibility shim — canonical module lives in `hshelm_operator.perception.print_info`."""
import sys as _sys
import hshelm_operator.perception.print_info as _target

_sys.modules[__name__] = _target
