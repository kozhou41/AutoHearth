"""Compatibility shim — canonical module lives in `hshelm_operator.core.domain.cards`."""
import sys as _sys
import hshelm_operator.core.domain.cards as _target

_sys.modules[__name__] = _target
