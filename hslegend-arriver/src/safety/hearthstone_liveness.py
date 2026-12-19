"""Compatibility shim — canonical module lives in `hshelm_operator.guardian.safety.hearthstone_liveness`."""
import sys as _sys
import hshelm_operator.guardian.safety.hearthstone_liveness as _target

_sys.modules[__name__] = _target
