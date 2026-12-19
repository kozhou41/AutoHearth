"""Compatibility shim — canonical module lives in `hshelm_operator.core.bootstrap.logging_setup`."""
import sys as _sys
import hshelm_operator.core.bootstrap.logging_setup as _target

_sys.modules[__name__] = _target
