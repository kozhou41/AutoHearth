"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.legacy.card_queries`."""
import sys as _sys
import hshelm_operator.core.adapters.legacy.card_queries as _target

_sys.modules[__name__] = _target
