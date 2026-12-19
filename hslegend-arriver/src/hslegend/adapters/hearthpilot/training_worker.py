"""Compatibility shim — canonical module lives in `hshelm_sim_pilot.training_worker`."""
import sys as _sys
import hshelm_sim_pilot.training_worker as _target

if __name__ == "__main__":
    raise SystemExit(_target.main())

_sys.modules[__name__] = _target
