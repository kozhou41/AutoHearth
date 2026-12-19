"""Compatibility shim — canonical module lives in `hshelm_operator.guardian.selfcheck`."""
import sys as _sys
import hshelm_operator.guardian.selfcheck as _target

_sys.modules[__name__] = _target
