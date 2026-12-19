"""Compatibility shim — canonical module lives in `hshelm_operator.actuator.game_state.hand_target`."""
import sys as _sys
import hshelm_operator.actuator.game_state.hand_target as _target

_sys.modules[__name__] = _target
