"""Compatibility shim — canonical module lives in `hshelm_sim_pilot.training_service`."""
import sys as _sys
import hshelm_sim_pilot.training_service as _target

_sys.modules[__name__] = _target
