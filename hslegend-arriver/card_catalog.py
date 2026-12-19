"""Compatibility shim — canonical module lives in `hshelm_operator.perception.card_catalog`."""
import sys as _sys
import hshelm_operator.perception.card_catalog as _target

_sys.modules[__name__] = _target
