"""Compatibility shim — canonical module lives in `hshelm_sim_pilot.advisor`."""
import sys as _sys
import hshelm_sim_pilot.advisor as _target

_sys.modules[__name__] = _target
