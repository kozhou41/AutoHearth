"""Compatibility shim — canonical module lives in `hshelm_operator.core.domain.actions`."""
import sys as _sys
import hshelm_operator.core.domain.actions as _target

_sys.modules[__name__] = _target
