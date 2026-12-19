"""Compatibility shim — canonical module lives in `hshelm_operator.guardian.memory_watch`."""
import sys as _sys
import hshelm_operator.guardian.memory_watch as _target

_sys.modules[__name__] = _target
