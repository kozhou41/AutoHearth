"""Compatibility shim — canonical module lives in `hshelm_sim_pilot.planner`."""
import sys as _sys
import hshelm_sim_pilot.planner as _target

_sys.modules[__name__] = _target
