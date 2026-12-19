"""Compatibility shim — canonical module lives in `hshelm_operator.core.application.use_cases.one_game`."""
import sys as _sys
import hshelm_operator.core.application.use_cases.one_game as _target

_sys.modules[__name__] = _target
