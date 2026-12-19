"""Five-layer anti-rope MCP decision coordinator & stdio MCP server (`hshelm-mcp`).

Implements:
1. Opponent-turn peek (`hs_peek_opponent_turn`) so reasoning LLMs pre-think.
2. Trivial-turn short-circuit (`auto_end_trivial_turn`) when END_TURN is the only action.
3. Multi-step `TurnPlan` batch queue (`hs_submit_turn_plan`) with re-entry interruption
   on CHOICE/TIMELINE, newly drawn playable cards, or invalidated target `entity_id`.
4. Dual-brain delegation (`then="AUTO_FINISH"`) handing remaining micro-actions to fast local fallback.
5. Dual-watermark rope watchdog (`soft_rope_sec` pre-compute, `hard_rope_sec` / `rope_burning` takeover)
   + REAL wired `concede` signal propagated back into `ProtocolEngineBridge` and `FSM_action`.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from collections import deque
from typing import Any, Callable, Optional

from hshelm_protocol import (
    DecisionTrace,
    GameAction,
    GameObservation,
    StrategyProvider,
    TurnPlan,
    TurnPlanContinuation,
)


class McpDecisionCoordinator:
    """Thread-safe coordinator shared between the live match FSM and MCP tool handlers."""

    def __init__(
        self,
        *,
        fallback_provider: Optional[StrategyProvider] = None,
        soft_rope_sec: float = 20.0,
        hard_rope_sec: float = 10.0,
        agent_wait_timeout_sec: float = 12.0,
        auto_end_trivial_turn: bool = True,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.fallback_provider = fallback_provider
        self.soft_rope_sec = float(soft_rope_sec)
        self.hard_rope_sec = float(hard_rope_sec)
        self.agent_wait_timeout_sec = float(agent_wait_timeout_sec)
        self.auto_end_trivial_turn = bool(auto_end_trivial_turn)
        self._clock = clock

        self._cond = threading.Condition()
        self._latest_obs: Optional[GameObservation] = None
        self._waiting_obs: Optional[GameObservation] = None
        self._waiting_turn: int = 0
        self._queued_actions: deque[GameAction] = deque()
        self._queued_reason: str = ""
        self._queued_then: TurnPlanContinuation = "WAIT"
        self._queued_turn: int = 0
        self._queued_hand_count: int = 0
        self._auto_finish_turn: Optional[int] = None
        self._precomputed_fallback: Optional[tuple[int, int, DecisionTrace]] = None
        self._last_rope_event: Optional[dict[str, Any]] = None
        self._paused: bool = False
        self._concede_requested: bool = False
        self._queue_next_requested: bool = False
        self._stats = {
            "agent_plans_submitted": 0,
            "agent_actions_executed": 0,
            "rope_takeovers": 0,
            "trivial_auto_ends": 0,
            "reentry_interrupts": 0,
            "concede_requests": 0,
        }

    def update_observation(self, obs: GameObservation) -> None:
        with self._cond:
            self._latest_obs = obs
            if not obs.is_my_turn or obs.phase == "GAME_OVER":
                self._queued_actions.clear()
                self._auto_finish_turn = None
            self._cond.notify_all()

    def peek_opponent_turn(self, *, include_card_text: bool = True) -> dict[str, Any]:
        with self._cond:
            obs = self._latest_obs
            if obs is None:
                return {"ok": False, "status": "NO_MATCH", "message": "当前暂无活跃对局快照"}
            return {
                "ok": True,
                "status": "MY_TURN" if obs.is_my_turn else "OPPONENT_TURN",
                "observation": obs.to_compact_prompt_view(include_card_text=include_card_text),
            }

    def wait_decision(
        self,
        *,
        timeout_ms: int = 15000,
        include_card_text: bool = True,
    ) -> dict[str, Any]:
        deadline = self._clock() + max(0.05, float(timeout_ms) / 1000.0)
        with self._cond:
            while True:
                if self._last_rope_event is not None:
                    ev = self._last_rope_event
                    self._last_rope_event = None
                    return {
                        "ok": True,
                        "status": "ROPE_FALLBACK_TAKEN",
                        "event": ev,
                        "latest_obs": (
                            self._latest_obs.to_compact_prompt_view(include_card_text=include_card_text)
                            if self._latest_obs
                            else None
                        ),
                    }
                if self._waiting_obs is not None:
                    return {
                        "ok": True,
                        "status": "DECISION_REQUIRED",
                        "observation": self._waiting_obs.to_compact_prompt_view(
                            include_card_text=include_card_text
                        ),
                    }
                remaining = deadline - self._clock()
                if remaining <= 0:
                    return {
                        "ok": True,
                        "status": "WAIT_TIMEOUT",
                        "latest_obs": (
                            self._latest_obs.to_compact_prompt_view(include_card_text=include_card_text)
                            if self._latest_obs
                            else None
                        ),
                    }
                self._cond.wait(timeout=remaining)

    def submit_turn_plan(
        self,
        *,
        action_ids: Optional[list[int]] = None,
        actions: Optional[list[dict[str, Any]]] = None,
        reason: str = "",
        then: TurnPlanContinuation = "WAIT",
    ) -> dict[str, Any]:
        with self._cond:
            obs = self._waiting_obs or self._latest_obs
            resolved: list[GameAction] = []
            if action_ids:
                legal = list((obs.legal_actions if obs else ()) or ())
                for aid in action_ids:
                    idx = int(aid)
                    if idx < 0 or idx >= len(legal):
                        return {
                            "ok": False,
                            "error": f"action_id={idx} 越界（当前合法动作数={len(legal)}）",
                        }
                    resolved.append(legal[idx])
            elif actions:
                for raw_act in actions:
                    resolved.append(GameAction.from_dict(raw_act))

            if not resolved and then == "END_TURN":
                resolved.append(GameAction.end_turn())
            if not resolved and then != "AUTO_FINISH":
                return {"ok": False, "error": "必须提供 action_ids/actions 或设置 then='AUTO_FINISH'/'END_TURN'"}

            self._queued_actions = deque(resolved)
            self._queued_reason = str(reason or "MCP Agent 决策")
            self._queued_then = then
            self._queued_turn = obs.turn if obs else 0
            self._queued_hand_count = obs.me.hand_count if (obs and obs.me) else 0
            if then == "AUTO_FINISH" and not resolved and obs is not None:
                self._auto_finish_turn = obs.turn
            self._waiting_obs = None
            self._stats["agent_plans_submitted"] += 1
            self._cond.notify_all()
            return {
                "ok": True,
                "queued_count": len(resolved),
                "then": then,
                "reason": self._queued_reason,
            }

    def match_control(self, op: str, *, deck_slot: Optional[int] = None) -> dict[str, Any]:
        cmd = str(op or "status").strip().lower()
        with self._cond:
            if cmd == "pause":
                self._paused = True
            elif cmd == "resume":
                self._paused = False
            elif cmd == "concede":
                self._concede_requested = True
                self._stats["concede_requests"] += 1
                self._cond.notify_all()
            elif cmd == "queue_next":
                self._queue_next_requested = True
            elif cmd != "status":
                return {"ok": False, "error": f"不支持的 match_control op={cmd!r}"}
            return {
                "ok": True,
                "op": cmd,
                "paused": self._paused,
                "concede_requested": self._concede_requested,
                "queue_next_requested": self._queue_next_requested,
                "waiting_for_agent": self._waiting_obs is not None,
                "queued_actions": len(self._queued_actions),
                "soft_rope_sec": self.soft_rope_sec,
                "hard_rope_sec": self.hard_rope_sec,
                "stats": dict(self._stats),
                "deck_slot": deck_slot,
            }

    def consume_concede_request(self) -> bool:
        with self._cond:
            if self._concede_requested:
                self._concede_requested = False
                return True
            return False

    def _should_interrupt_queue(self, obs: GameObservation) -> Optional[str]:
        if obs.turn != self._queued_turn:
            return "turn_changed"
        if obs.phase in ("CHOICE", "TIMELINE", "MULLIGAN"):
            return f"phase_{obs.phase.lower()}"
        if obs.me is not None and obs.me.hand_count > self._queued_hand_count:
            # New card drawn mid-turn that is affordable -> re-enter agent
            if any(c.cost <= obs.me.mana for c in obs.me.hand[self._queued_hand_count:]):
                return "drawn_playable_card"
        if self._queued_actions:
            nxt = self._queued_actions[0]
            if nxt.target and nxt.target.entity_id is not None and obs.opponent is not None:
                if nxt.target.zone == "ENEMY_BOARD":
                    live_ids = {m.entity_id for m in obs.opponent.board}
                    if nxt.target.entity_id not in live_ids:
                        return "target_vanished"
        return None

    def _run_fallback(self, obs: GameObservation, *, tag: str) -> DecisionTrace:
        if self.fallback_provider is not None:
            fb = self.fallback_provider.decide(obs)
            return DecisionTrace(
                action=fb.action,
                winrate=fb.winrate,
                confidence=fb.confidence,
                reason=f"[{tag}] {fb.reason}",
                plan_preview=fb.plan_preview,
                provider_id=f"mcp:{tag}",
            )
        return DecisionTrace(action=GameAction.end_turn(), reason=f"[{tag}] 默认结束回合", provider_id=f"mcp:{tag}")

    def request_decision(self, obs: GameObservation) -> DecisionTrace:
        """Called synchronously by the live match loop on each decision step."""
        with self._cond:
            self._latest_obs = obs

            # 0. Honor wired MCP concede immediately!
            if self._concede_requested:
                self._concede_requested = False
                self._queued_actions.clear()
                return DecisionTrace(
                    action=GameAction.concede(),
                    reason="MCP Agent 发起认输投降",
                    provider_id="mcp:agent",
                )

            # 1. Layer 2: trivial turn short-circuit
            if (
                self.auto_end_trivial_turn
                and obs.phase == "MAIN_ACTION"
                and obs.legal_actions is not None
                and len(obs.legal_actions) == 1
                and obs.legal_actions[0].type == "END_TURN"
            ):
                self._stats["trivial_auto_ends"] += 1
                return DecisionTrace(
                    action=GameAction.end_turn(),
                    reason="本回合仅剩结束回合，本地零延迟秒点",
                    provider_id="mcp:trivial_short_circuit",
                )

            # 2. Layer 4: AUTO_FINISH active for this turn
            if self._auto_finish_turn == obs.turn and obs.phase == "MAIN_ACTION":
                return self._run_fallback(obs, tag="AUTO_FINISH")

            # 3. Layer 3: queued TurnPlan with re-entry gate
            if self._queued_actions:
                interrupt = self._should_interrupt_queue(obs)
                if interrupt is not None:
                    self._queued_actions.clear()
                    self._stats["reentry_interrupts"] += 1
                else:
                    act = self._queued_actions.popleft()
                    self._stats["agent_actions_executed"] += 1
                    self._queued_hand_count = obs.me.hand_count if obs.me else 0
                    if not self._queued_actions:
                        if self._queued_then == "AUTO_FINISH":
                            self._auto_finish_turn = obs.turn
                        elif self._queued_then == "END_TURN" and act.type != "END_TURN":
                            self._queued_actions.append(GameAction.end_turn())
                    return DecisionTrace(
                        action=act,
                        reason=self._queued_reason,
                        plan_preview=tuple(a.summary() for a in list(self._queued_actions)[:3]),
                        provider_id="mcp:agent",
                    )

            # 4. Layer 5: Immediate hard-rope takeover check
            rope = obs.rope_remaining_sec
            if (rope is not None and rope <= self.hard_rope_sec) or (obs.rope_burning and (rope is None or rope <= self.hard_rope_sec + 3.0)):
                trace = self._run_fallback(obs, tag="ROPE_FALLBACK")
                self._stats["rope_takeovers"] += 1
                self._last_rope_event = {
                    "turn": obs.turn,
                    "rope_remaining_sec": rope,
                    "rope_burning": obs.rope_burning,
                    "executed": trace.action.summary(),
                }
                self._cond.notify_all()
                return trace

            # Soft-rope precomputation
            if rope is not None and rope <= self.soft_rope_sec:
                self._precomputed_fallback = (obs.turn, obs.log_revision, self._run_fallback(obs, tag="ROPE_FALLBACK"))

            # Wait for MCP agent submission within safe rope budget
            max_wait = self.agent_wait_timeout_sec
            if rope is not None:
                max_wait = min(max_wait, max(0.05, rope - self.hard_rope_sec))
            deadline = self._clock() + max_wait

            self._waiting_obs = obs
            self._waiting_turn = obs.turn
            self._cond.notify_all()

            while not self._queued_actions and not self._concede_requested and self._auto_finish_turn != obs.turn:
                remaining = deadline - self._clock()
                if remaining <= 0:
                    break
                self._cond.wait(timeout=remaining)

            self._waiting_obs = None

            if self._concede_requested:
                self._concede_requested = False
                return DecisionTrace(action=GameAction.concede(), reason="MCP Agent 发起认输投降", provider_id="mcp:agent")

            if self._auto_finish_turn == obs.turn and obs.phase == "MAIN_ACTION":
                return self._run_fallback(obs, tag="AUTO_FINISH")

            if self._queued_actions:
                act = self._queued_actions.popleft()
                self._stats["agent_actions_executed"] += 1
                self._queued_hand_count = obs.me.hand_count if obs.me else 0
                if not self._queued_actions and self._queued_then == "AUTO_FINISH":
                    self._auto_finish_turn = obs.turn
                return DecisionTrace(
                    action=act,
                    reason=self._queued_reason,
                    plan_preview=tuple(a.summary() for a in list(self._queued_actions)[:3]),
                    provider_id="mcp:agent",
                )

            # Timed out -> execute precomputed or fresh fallback!
            if (
                self._precomputed_fallback is not None
                and self._precomputed_fallback[0] == obs.turn
                and self._precomputed_fallback[1] == obs.log_revision
            ):
                trace = self._precomputed_fallback[2]
            else:
                trace = self._run_fallback(obs, tag="ROPE_FALLBACK")
            self._stats["rope_takeovers"] += 1
            self._last_rope_event = {
                "turn": obs.turn,
                "rope_remaining_sec": rope,
                "executed": trace.action.summary(),
            }
            self._cond.notify_all()
            return trace


class McpHostedStrategyProvider(StrategyProvider):
    """`StrategyProvider` delegating live decisions to `McpDecisionCoordinator`."""

    provider_id = "mcp:agent"

    def __init__(
        self,
        coordinator: McpDecisionCoordinator,
        *,
        fallback_provider: Optional[StrategyProvider] = None,
    ) -> None:
        self.coordinator = coordinator
        if fallback_provider is not None:
            self.coordinator.fallback_provider = fallback_provider

    def decide(self, obs: GameObservation) -> DecisionTrace:
        return self.coordinator.request_decision(obs)


GLOBAL_MCP_COORDINATOR = McpDecisionCoordinator()


def _http_call(base_url: str, path: str, payload: Optional[dict[str, Any]] = None, *, timeout: float = 30.0) -> dict[str, Any]:
    url = base_url.rstrip("/") + path
    if payload is None:
        req = urllib.request.Request(url, method="GET")
    else:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def main() -> int:
    """Run the stdio `hshelm-mcp` server for Claude Desktop / Cursor / Codex."""
    from mcp.server.mcpserver import MCPServer

    web_url = os.environ.get("HSHELM_WEB_URL", "").strip()
    server = MCPServer(
        name="hshelm-mcp",
        version="0.2.0",
        instructions=(
            "HearthStoneHelm 实时对局 MCP 服务（含五层防烧绳双脑协同）。"
            "对手回合可调用 hs_peek_opponent_turn 预思考；我方回合调用 hs_wait_decision 获取带中文卡面与编号菜单的战况，"
            "再通过 hs_submit_turn_plan 一次性提交整回合连招动作。"
        ),
    )

    @server.tool()
    def hs_wait_decision(timeout_ms: int = 15000, include_card_text: bool = True) -> str:
        """阻塞等待我方决策点，返回精简牌面与带整数编号的合法动作菜单。"""
        if web_url:
            data = _http_call(
                web_url,
                "/api/mcp/wait_decision",
                {"timeout_ms": timeout_ms, "include_card_text": include_card_text},
                timeout=max(5.0, timeout_ms / 1000.0 + 5.0),
            )
        else:
            data = GLOBAL_MCP_COORDINATOR.wait_decision(timeout_ms=timeout_ms, include_card_text=include_card_text)
        return json.dumps(data, ensure_ascii=False, indent=2)

    @server.tool()
    def hs_peek_opponent_turn(include_card_text: bool = True) -> str:
        """对手回合非阻塞预读当前公开盘面，供慢速模型提前规划。"""
        if web_url:
            data = _http_call(web_url, f"/api/mcp/peek_opponent_turn?include_card_text={int(include_card_text)}")
        else:
            data = GLOBAL_MCP_COORDINATOR.peek_opponent_turn(include_card_text=include_card_text)
        return json.dumps(data, ensure_ascii=False, indent=2)

    @server.tool()
    def hs_submit_turn_plan(
        action_ids: list[int],
        reason: str = "",
        then: str = "WAIT",
    ) -> str:
        """提交一步或整回合动作编号队列；then 可选 WAIT / AUTO_FINISH / END_TURN。"""
        then_norm: TurnPlanContinuation = then if then in ("WAIT", "AUTO_FINISH", "END_TURN") else "WAIT"
        if web_url:
            data = _http_call(
                web_url,
                "/api/mcp/submit_turn_plan",
                {"action_ids": action_ids, "reason": reason, "then": then_norm},
            )
        else:
            data = GLOBAL_MCP_COORDINATOR.submit_turn_plan(action_ids=action_ids, reason=reason, then=then_norm)
        return json.dumps(data, ensure_ascii=False, indent=2)

    @server.tool()
    def hs_match_control(op: str = "status", deck_slot: Optional[int] = None) -> str:
        """控制对局或查询状态：status / pause / resume / queue_next / concede。"""
        if web_url:
            data = _http_call(web_url, "/api/mcp/match_control", {"op": op, "deck_slot": deck_slot})
        else:
            data = GLOBAL_MCP_COORDINATOR.match_control(op, deck_slot=deck_slot)
        return json.dumps(data, ensure_ascii=False, indent=2)

    server.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
