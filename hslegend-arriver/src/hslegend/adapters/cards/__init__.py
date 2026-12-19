"""Compatibility shim — canonical package lives in `hshelm_operator.core.adapters.cards`."""
import sys as _sys
import hshelm_operator.core.adapters.cards as _target

_sys.modules[__name__] = _target
