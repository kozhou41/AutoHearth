"""Compatibility shim — canonical HearthPilot package lives in `hshelm_sim_pilot`."""
from hshelm_sim_pilot.planner import (
    HearthPilotPlanner,
    list_checkpoints,
    list_strategy_labels,
    probe_hearthpilot_environment,
)

__all__ = [
    "HearthPilotPlanner",
    "list_checkpoints",
    "list_strategy_labels",
    "probe_hearthpilot_environment",
]
