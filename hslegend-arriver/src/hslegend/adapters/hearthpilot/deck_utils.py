"""Compatibility shim — canonical module lives in `hshelm_sim_pilot.deck_utils`."""
import sys as _sys
import hshelm_sim_pilot.deck_utils as _target

_sys.modules[__name__] = _target
