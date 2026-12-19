"""Compatibility shim — canonical module lives in `hshelm_operator.core.adapters.platform.macos`."""
import sys as _sys
import hshelm_operator.core.adapters.platform.macos as _target

_sys.modules[__name__] = _target
