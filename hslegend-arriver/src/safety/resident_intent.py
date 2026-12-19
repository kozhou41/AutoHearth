"""Compatibility shim — canonical module lives in `hshelm_operator.guardian.safety.resident_intent`."""
import sys as _sys
import hshelm_operator.guardian.safety.resident_intent as _target

_sys.modules[__name__] = _target
