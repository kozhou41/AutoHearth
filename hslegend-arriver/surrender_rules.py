"""Compatibility shim — canonical module lives in `hshelm_operator.guardian.surrender_rules`."""
import sys as _sys
import hshelm_operator.guardian.surrender_rules as _target

_sys.modules[__name__] = _target
