"""Desktop & operator host helpers for mounting SDK strategies, plugins, and MCP hosting."""

from __future__ import annotations

import os
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable, Optional

from hshelm_operator.mcp.gateway import GLOBAL_MCP_COORDINATOR, McpHostedStrategyProvider
from hshelm_operator.paths import resolve_project_root, resolve_runtime_dir
from hshelm_operator.perception.observation_adapter import observation_from_strategy_state
from hshelm_operator.runtime.bridge import ProtocolEngineBridge
from hshelm_operator.runtime.runners import MountedPluginRecord, PluginRegistryManager

MCP_STRATEGY_KEY = "mcp:agent"
MCP_STRATEGY_LABEL = "MCP 智能体托管 · 五层防烧绳协同"
SDK_STRATEGY_PREFIXES = ("rule:", "ext:", "http:")

DEFAULT_MCP_HOSTING: dict[str, Any] = {
    "fallback_strategy": "rule:tempo",
    "soft_rope_sec": 20.0,
    "hard_rope_sec": 10.0,
    "agent_wait_timeout_sec": 12.0,
    "auto_end_trivial_turn": True,
    "record_matches": False,
}

_REGISTRY_LOCK = threading.RLock()
_REGISTRY_SINGLETON: Optional[PluginRegistryManager] = None
_REGISTRY_HOME: Optional[Path] = None


def is_sdk_strategy_key(key: Optional[str]) -> bool:
    text = str(key or "").strip()
    if not text:
        return False
    return text == MCP_STRATEGY_KEY or text.startswith(SDK_STRATEGY_PREFIXES)


def resolve_plugins_home() -> Path:
    env_dir = os.environ.get("HSHELM_PLUGINS_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return (resolve_runtime_dir() / "plugins").resolve()


def get_plugin_registry() -> PluginRegistryManager:
    global _REGISTRY_SINGLETON, _REGISTRY_HOME
    target_home = resolve_plugins_home()
    with _REGISTRY_LOCK:
        if _REGISTRY_SINGLETON is None or _REGISTRY_HOME != target_home:
            _REGISTRY_SINGLETON = PluginRegistryManager(plugins_home=target_home)
            _REGISTRY_HOME = target_home
        return _REGISTRY_SINGLETON


def _builtin_rule_labels() -> dict[str, str]:
    try:
        from hshelm_strategies import list_builtin_rule_strategies

        return list_builtin_rule_strategies()
    except Exception:
        return {}


def _create_builtin_rule(key: str):
    from hshelm_strategies import create_builtin_strategy

    return create_builtin_strategy(key)


def sdk_strategy_choices() -> dict[str, str]:
    choices: dict[str, str] = {}
    for key, label in _builtin_rule_labels().items():
        choices[key] = f"内置规则 · {label}"
    choices[MCP_STRATEGY_KEY] = MCP_STRATEGY_LABEL
    try:
        for rec in get_plugin_registry().list_plugins():
            if not rec.enabled:
                continue
            if rec.source_type == "http":
                choices[rec.key] = f"远程策略 · {rec.name}"
            else:
                ver = f" v{rec.version}" if rec.version else ""
                choices[rec.key] = f"外部策略 · {rec.name}{ver}"
    except Exception:
        pass
    return choices


def sdk_strategy_metadata() -> dict[str, dict[str, Any]]:
    meta: dict[str, dict[str, Any]] = {}
    for key, label in _builtin_rule_labels().items():
        meta[key] = {"deck_code": "", "source_type": "builtin_rule", "clean_name": label}
    meta[MCP_STRATEGY_KEY] = {
        "deck_code": "",
        "source_type": "mcp",
        "clean_name": MCP_STRATEGY_LABEL,
    }
    try:
        for rec in get_plugin_registry().list_plugins():
            if not rec.enabled:
                continue
            meta[rec.key] = {
                "deck_code": rec.deck_code or "",
                "deck_name": rec.deck_name or "",
                "source_type": rec.source_type,
                "location": rec.location,
                "version": rec.version,
                "timeout_ms": rec.timeout_ms,
                "clean_name": rec.name,
            }
    except Exception:
        pass
    return meta


def normalize_mcp_hosting_settings(raw: Any) -> dict[str, Any]:
    cfg = dict(DEFAULT_MCP_HOSTING)
    rules = _builtin_rule_labels()
    if isinstance(raw, dict):
        fb = str(raw.get("fallback_strategy") or "").strip()
        if fb and (fb in rules or fb.startswith("ext:")):
            cfg["fallback_strategy"] = fb
        for fkey, low, high in (
            ("soft_rope_sec", 8.0, 50.0),
            ("hard_rope_sec", 5.0, 35.0),
            ("agent_wait_timeout_sec", 0.2, 45.0),
        ):
            if raw.get(fkey) is not None:
                try:
                    val = float(raw[fkey])
                    if val == val:
                        cfg[fkey] = max(low, min(high, val))
                except (TypeError, ValueError):
                    pass
        if raw.get("auto_end_trivial_turn") is not None:
            cfg["auto_end_trivial_turn"] = bool(raw["auto_end_trivial_turn"])
        if raw.get("record_matches") is not None:
            cfg["record_matches"] = bool(raw["record_matches"])
    if cfg["hard_rope_sec"] > cfg["soft_rope_sec"]:
        cfg["hard_rope_sec"] = cfg["soft_rope_sec"]
    return cfg


def sync_mcp_coordinator(mcp_cfg: Optional[dict[str, Any]]) -> None:
    norm = normalize_mcp_hosting_settings(mcp_cfg)
    fb_key = norm["fallback_strategy"]
    fb_provider = None
    try:
        if fb_key.startswith("ext:"):
            fb_provider = get_plugin_registry().create_provider(fb_key, fallback_provider=_create_builtin_rule("rule:tempo"))
        else:
            fb_provider = _create_builtin_rule(fb_key)
    except Exception:
        try:
            fb_provider = _create_builtin_rule("rule:tempo")
        except Exception:
            fb_provider = None

    GLOBAL_MCP_COORDINATOR.fallback_provider = fb_provider
    GLOBAL_MCP_COORDINATOR.soft_rope_sec = float(norm["soft_rope_sec"])
    GLOBAL_MCP_COORDINATOR.hard_rope_sec = float(norm["hard_rope_sec"])
    GLOBAL_MCP_COORDINATOR.agent_wait_timeout_sec = float(norm["agent_wait_timeout_sec"])
    GLOBAL_MCP_COORDINATOR.auto_end_trivial_turn = bool(norm["auto_end_trivial_turn"])


def update_mcp_live_observation(
    state: Any,
    *,
    deck_name: str = "",
    deck_code: str = "",
    rope_remaining_sec: Optional[float] = None,
    rope_burning: bool = False,
) -> None:
    if state is None:
        return
    try:
        obs = observation_from_strategy_state(
            state,
            deck_name=deck_name,
            deck_code=deck_code,
            rope_remaining_sec=rope_remaining_sec,
            rope_burning=rope_burning,
        )
        GLOBAL_MCP_COORDINATOR.update_observation(obs)
    except Exception:
        pass


def build_sdk_decision_engine(
    strategy_key: str,
    *,
    mcp_cfg: Optional[dict[str, Any]] = None,
    report: Callable[[str], None] = print,
) -> ProtocolEngineBridge:
    key = str(strategy_key or "").strip()
    norm_mcp = normalize_mcp_hosting_settings(mcp_cfg)
    sync_mcp_coordinator(norm_mcp)

    fallback_provider = GLOBAL_MCP_COORDINATOR.fallback_provider
    if fallback_provider is None:
        try:
            fallback_provider = _create_builtin_rule("rule:tempo")
        except Exception:
            fallback_provider = None

    deck_name = ""
    deck_code = ""

    if key.startswith("rule:"):
        provider = _create_builtin_rule(key)
        deck_name = _builtin_rule_labels().get(key, key)
    elif key == MCP_STRATEGY_KEY:
        provider = McpHostedStrategyProvider(GLOBAL_MCP_COORDINATOR, fallback_provider=fallback_provider)
        deck_name = "MCP Agent"
    elif key.startswith(("ext:", "http:")):
        reg = get_plugin_registry()
        rec = reg.get_plugin(key)
        if rec is None:
            raise KeyError(f"未找到外部策略插件: {key}")
        deck_name = rec.deck_name or rec.name
        deck_code = rec.deck_code or ""
        provider = reg.create_provider(key, fallback_provider=fallback_provider)
    else:
        raise KeyError(f"不支持的 SDK 策略标识: {key}")

    record_dir: Optional[Path] = None
    if norm_mcp.get("record_matches"):
        record_dir = resolve_runtime_dir() / "logs" / "sdk_trajectories"

    return ProtocolEngineBridge(
        provider,
        strategy_key=key,
        deck_name=deck_name,
        deck_code=deck_code,
        report=report,
        record_dir=record_dir,
    )


def import_zip_bytes(filename: str, raw_bytes: bytes) -> MountedPluginRecord:
    safe_suffix = ".zip" if not str(filename or "").endswith(".zip") else ""
    base_name = Path(filename or "strategy.zip").name + safe_suffix
    with tempfile.TemporaryDirectory(prefix="hshelm_zip_") as tmp_dir:
        tmp_zip = Path(tmp_dir) / base_name
        tmp_zip.write_bytes(raw_bytes)
        return get_plugin_registry().import_zip_package(tmp_zip)


def discover_template_dir() -> str:
    cand = resolve_project_root() / "packages" / "hshelm-strategy-template"
    if cand.is_dir() and (cand / "hshelm.toml").is_file():
        return str(cand.resolve())
    return ""


def build_mcp_client_config(server_url: str) -> dict[str, Any]:
    python_bin = sys.executable or "python3"
    pkg_root = resolve_project_root() / "packages"
    py_paths = [
        str(p)
        for p in sorted(pkg_root.glob("*/src"))
        if p.is_dir()
    ]
    env_block: dict[str, str] = {
        "HSHELM_WEB_URL": server_url.rstrip("/"),
        "PYTHONUTF8": "1",
    }
    if py_paths:
        env_block["PYTHONPATH"] = os.pathsep.join(py_paths)
    return {
        "mcpServers": {
            "hshelm-mcp": {
                "command": python_bin,
                "args": ["-m", "hshelm_operator.mcp.gateway"],
                "env": env_block,
            }
        }
    }


def plugins_overview_payload(
    *,
    mcp_cfg: Optional[dict[str, Any]] = None,
    server_url: str = "",
) -> dict[str, Any]:
    norm_mcp = normalize_mcp_hosting_settings(mcp_cfg)
    sync_mcp_coordinator(norm_mcp)
    plugins = [rec.to_dict() for rec in get_plugin_registry().list_plugins()]
    builtin_rules = [{"key": k, "label": lbl} for k, lbl in _builtin_rule_labels().items()]
    eff_url = server_url.strip()
    return {
        "ok": True,
        "plugins_home": str(get_plugin_registry().plugins_home),
        "template_dir": discover_template_dir(),
        "plugins": plugins,
        "builtin_rules": builtin_rules,
        "mcp_strategy_key": MCP_STRATEGY_KEY,
        "mcp_hosting": {
            **norm_mcp,
            "telemetry": GLOBAL_MCP_COORDINATOR.match_control("status"),
            "server_url": eff_url,
            "mcp_config_json": build_mcp_client_config(eff_url) if eff_url else None,
        },
    }


class SdkReadOnlyAdvisor:
    """Read-only floating-overlay advisor for any SDK strategy (`rule:*`, `ext:*`, `http:*`, `mcp:agent`)."""

    def __init__(
        self,
        root: Path,
        strategy: str,
        emit: Callable[[str], None],
        *,
        mcp_cfg: Optional[dict[str, Any]] = None,
    ) -> None:
        from hshelm_operator.perception.log_state import LogState

        self.root = Path(root)
        self.strategy = strategy
        self.emit = emit
        self._mcp_cfg = mcp_cfg
        self.match: Optional[dict[str, Any]] = None
        self.stopped = threading.Event()
        self._path: Optional[Path] = None
        self._offset: int = 0
        self._inode: Optional[int] = None
        self._state = LogState()
        self._bridge: Optional[ProtocolEngineBridge] = None
        self._decision: Any = None
        self._reports: list[str] = []

    def stop(self) -> None:
        self.stopped.set()

    def close(self) -> None:
        if self._bridge is not None:
            self._bridge.close()
        self._bridge = None
        self._path = None
        self._decision = None
        self.match = None

    def _read(self, path: Path) -> None:
        from hshelm_operator.perception import log_op
        from hshelm_operator.perception.log_state import LogState, update_state

        stat = path.stat()
        if path != self._path or stat.st_ino != self._inode or stat.st_size < self._offset:
            self.close()
            self._state = LogState()
            self._bridge = build_sdk_decision_engine(
                self.strategy, mcp_cfg=self._mcp_cfg, report=self._reports.append
            )
            self._path, self._inode, self._offset = path, stat.st_ino, 0
        if stat.st_size == self._offset:
            return
        with path.open("rb") as fh:
            fh.seek(self._offset)
            data = fh.read()
        end = data.rfind(b"\n") + 1
        if not end:
            return
        self._offset += end
        start = data.rfind(b"GameState.DebugPrintPower() - CREATE_GAME", 0, end)
        start = data.rfind(b"\n", 0, start) + 1 if start >= 0 else 0
        lines = data[start:end].decode("utf-8", errors="replace").splitlines()
        for line in lines:
            rec = log_op.parse_line(line)
            if rec is not None:
                update_state(self._state, rec)
        if start or any(line.endswith(" - CREATE_GAME") for line in lines):
            self.match = None
            self._decision = None
            if self._bridge is not None:
                self._bridge.reset_game()

    def poll(self) -> None:
        import time as _time
        from hshelm_operator.perception.power_log import find_latest_power_log
        from hshelm_operator.perception.strategy import StrategyState

        path = find_latest_power_log(self.root)
        if not path:
            self.close()
            return
        self._read(path)
        state = self._state
        if not state.available or not state.my_entity_id or state.is_end:
            self.match = None
            self._decision = None
            return
        turn = state.game_num_turns_in_play
        mulligan = state.game_step == "BEGIN_MULLIGAN"
        ours = state.is_my_turn
        previous = self.match or {}
        key = (turn, state.revision, mulligan, state.general_choice_id) if (ours or mulligan) else None
        changed = key != self._decision or turn != previous.get("turn")
        self.match = {
            "id": previous.get("id") or str(_time.monotonic_ns()),
            "started": previous.get("started") or _time.time(),
            "turn": turn,
            "our_turn": ours,
            "mulligan": mulligan,
            "recommendation": None if changed else previous.get("recommendation"),
        }
        if turn != previous.get("turn") or ours != previous.get("our_turn"):
            self.emit("起手换牌" if mulligan else ("我方回合开始" if ours else "对手回合开始"))
        snap = StrategyState(state)
        snap.log_revision = state.revision
        if self.strategy == MCP_STRATEGY_KEY:
            rem = self._bridge.notify_turn_state(turn, is_my_turn=ours) if self._bridge else None
            update_mcp_live_observation(snap, rope_remaining_sec=rem)
        if not key or not changed or self.stopped.is_set() or self._bridge is None:
            return
        self._reports.clear()
        if mulligan:
            slots = self._bridge.choose_mulligan(snap)
            rep = "、".join(f"{i + 1}号位" for i in slots)
            fallback = "替换 " + rep if slots else "全部保留"
        else:
            actions, _ = self._bridge.plan(snap, 0, stopped=self.stopped.is_set)
            if not actions:
                return
            fallback = actions[0].raw_instruction
        if self.stopped.is_set():
            return
        text = self._reports[-1] if self._reports else f"[策略推荐] T{turn} 推荐：{fallback}"
        text = text.replace("当前执行：", "当前推荐：")
        self._decision = key
        self.match = {**self.match, "recommendation": text}
        self.emit(text)
