"""Compatibility shim — canonical module lives in `hshelm_operator.core.domain.models`."""
import sys as _sys
import hshelm_operator.core.domain.models as _target

_sys.modules[__name__] = _target
