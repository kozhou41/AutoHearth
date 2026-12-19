"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.diag.github_reporter`."""
import sys as _sys
import hshelm_operator.core.adapters.diag.github_reporter as _target

_sys.modules[__name__] = _target
