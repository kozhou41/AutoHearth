"""Compatibility shim — canonical module lives in `hshelm_operator.guardian.safety.resident_supervisor`."""
import sys as _sys
import hshelm_operator.guardian.safety.resident_supervisor as _target

_sys.modules[__name__] = _target
