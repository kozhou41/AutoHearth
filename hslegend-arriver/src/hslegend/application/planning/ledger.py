"""Compatibility shim — canonical module lives in `hshelm_operator.core.application.planning.ledger`."""
import sys as _sys
import hshelm_operator.core.application.planning.ledger as _target

_sys.modules[__name__] = _target
