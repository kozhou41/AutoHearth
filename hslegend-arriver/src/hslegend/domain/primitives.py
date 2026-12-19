"""Compatibility shim — canonical module lives in `hshelm_operator.core.domain.primitives`."""
import sys as _sys
import hshelm_operator.core.domain.primitives as _target

_sys.modules[__name__] = _target
