"""Compatibility shim — canonical package lives in `hshelm_operator.core.adapters.artifacts`."""
import sys as _sys
import hshelm_operator.core.adapters.artifacts as _target

_sys.modules[__name__] = _target
