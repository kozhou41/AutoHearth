"""Compatibility shim — canonical module lives in `hshelm_operator.guardian.hs_restart`."""
import sys as _sys
import hshelm_operator.guardian.hs_restart as _target

_sys.modules[__name__] = _target
