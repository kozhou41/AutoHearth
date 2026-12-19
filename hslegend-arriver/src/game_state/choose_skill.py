"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.game_state.choose_skill`."""
import sys as _sys
import hshelm_operator.actuator.game_state.choose_skill as _target

_sys.modules[__name__] = _target
