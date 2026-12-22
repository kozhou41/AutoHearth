"""Public Arena card & class statistics feed (HSReplay free public endpoint with 24h disk cache)."""

from __future__ import annotations

import gzip
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from ..paths import resolve_runtime_root

DEFAULT_HSREPLAY_ARENA_URL = "https://hsreplay.net/api/v1/arena/card_stats/free/"
DEFAULT_CACHE_TTL_SECONDS = 24 * 3600.0
MAX_PAYLOAD_BYTES = 16 * 1024 * 1024

ARENA_CLASSES: tuple[str, ...] = (
    "DEATHKNIGHT",
    "DRUID",
    "HUNTER",
    "MAGE",
    "PALADIN",
    "PRIEST",
    "ROGUE",
    "SHAMAN",
    "WARLOCK",
    "WARRIOR",
    "DEMONHUNTER",
)

CLASS_ZH_LABELS: dict[str, str] = {
    "DEATHKNIGHT": "死亡骑士",
    "DRUID": "德鲁伊",
    "HUNTER": "猎人",
    "MAGE": "法师",
    "PALADIN": "圣骑士",
    "PRIEST": "牧师",
    "ROGUE": "潜行者",
    "SHAMAN": "萨满祭司",
    "WARLOCK": "术士",
    "WARRIOR": "战士",
    "DEMONHUNTER": "恶魔猎手",
    "NEUTRAL": "中立",
}


@dataclass(frozen=True)
class CardArenaStat:
    """Validated public Arena performance metrics for a single `card_id` within a class bucket."""

    card_id: str
    win_rate: float
    drawn_win_rate: float
    played_win_rate: float
    popularity: float
    avg_copies_in_deck: float
    num_games: int
    draft_only: bool = True
    package_only: bool = False
    package_key_card_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "card_id": self.card_id,
            "win_rate": self.win_rate,
            "drawn_win_rate": self.drawn_win_rate,
            "played_win_rate": self.played_win_rate,
            "popularity": self.popularity,
            "avg_copies_in_deck": self.avg_copies_in_deck,
            "num_games": self.num_games,
            "draft_only": self.draft_only,
            "package_only": self.package_only,
            "package_key_card_ids": list(self.package_key_card_ids),
        }


@dataclass(frozen=True)
class ClassArenaTier:
    """Derived Arena class strength from per-class games-weighted public stats."""

    hero_class: str
    name_zh: str
    win_rate: float
    raw_weighted_win_rate: float
    score_100: float
    rank: int
    sample_games: int
    card_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "hero_class": self.hero_class,
            "name_zh": self.name_zh,
            "win_rate": round(self.win_rate, 2),
            "raw_weighted_win_rate": round(self.raw_weighted_win_rate, 2),
            "score_100": round(self.score_100, 1),
            "rank": int(self.rank),
            "sample_games": int(self.sample_games),
            "card_count": int(self.card_count),
        }


@dataclass(frozen=True)
class ArenaStatsSnapshot:
    """Parsed immutable snapshot of public Arena card statistics and legendary groups."""

    all_cards: dict[str, CardArenaStat]
    per_class: dict[str, dict[str, CardArenaStat]]
    pool_card_ids: frozenset[str]
    legendary_packages: dict[str, tuple[str, ...]]
    class_tiers: dict[str, ClassArenaTier]
    pool_median_drawn_wr: float
    pool_sigma_drawn_wr: float
    meta_period_id: Optional[int]
    selected_params: tuple[str, ...]
    fetched_at: float
    source: str  # "network" | "cache" | "injected"


def _valid_rate(val: Any) -> Optional[float]:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if num != num or num <= 0.0 or num >= 100.0:
        return None
    return num


def _median_and_mad_sigma(values: list[float]) -> tuple[float, float]:
    if not values:
        return 50.0, 3.0
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    median = ordered[mid] if n % 2 == 1 else 0.5 * (ordered[mid - 1] + ordered[mid])
    abs_devs = sorted(abs(v - median) for v in ordered)
    mad = abs_devs[mid] if n % 2 == 1 else 0.5 * (abs_devs[mid - 1] + abs_devs[mid])
    sigma = max(1.5, mad * 1.4826)
    return median, sigma


def _parse_stat_row(raw: Any) -> Optional[CardArenaStat]:
    if not isinstance(raw, dict):
        return None
    cid = str(raw.get("card_id") or "").strip()
    if not cid or len(cid) > 64:
        return None
    wr = _valid_rate(raw.get("win_rate"))
    drawn = _valid_rate(raw.get("drawn_win_rate"))
    played = _valid_rate(raw.get("played_win_rate"))
    if wr is None and drawn is None:
        return None
    eff_wr = wr if wr is not None else float(drawn)  # type: ignore[arg-type]
    eff_drawn = drawn if drawn is not None else eff_wr
    eff_played = played if played is not None else eff_wr
    try:
        games = int(raw.get("num_games") or 0)
    except (TypeError, ValueError):
        return None
    if games < 0:
        return None
    try:
        pop = max(0.0, float(raw.get("popularity") or 0.0))
    except (TypeError, ValueError):
        pop = 0.0
    try:
        copies = max(0.0, float(raw.get("avg_copies_in_deck") or 1.0))
    except (TypeError, ValueError):
        copies = 1.0
    pkg_keys_raw = raw.get("package_key_card_ids")
    pkg_keys: tuple[str, ...] = ()
    if isinstance(pkg_keys_raw, list):
        pkg_keys = tuple(str(x).strip() for x in pkg_keys_raw if str(x).strip())
    return CardArenaStat(
        card_id=cid,
        win_rate=eff_wr,
        drawn_win_rate=eff_drawn,
        played_win_rate=eff_played,
        popularity=pop,
        avg_copies_in_deck=copies,
        num_games=games,
        draft_only=bool(raw.get("draft_only", True)),
        package_only=bool(raw.get("package_only", False)),
        package_key_card_ids=pkg_keys,
    )


def parse_hsreplay_arena_payload(
    payload: dict[str, Any],
    *,
    fetched_at: Optional[float] = None,
    source: str = "network",
) -> ArenaStatsSnapshot:
    """Validate and index an HSReplay `api/v1/arena/card_stats/free/` JSON payload."""
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise ValueError("HSReplay Arena payload missing 'data' object")

    raw_data: dict[str, Any] = payload["data"]
    all_cards: dict[str, CardArenaStat] = {}
    per_class: dict[str, dict[str, CardArenaStat]] = {}
    pool_ids: set[str] = set()

    for bucket_name, rows in raw_data.items():
        bkey = str(bucket_name or "").strip().upper()
        if not isinstance(rows, list):
            continue
        parsed_bucket: dict[str, CardArenaStat] = {}
        for row in rows:
            st = _parse_stat_row(row)
            if st is None:
                continue
            parsed_bucket[st.card_id] = st
            pool_ids.add(st.card_id)
        if bkey == "ALL":
            all_cards = parsed_bucket
        elif bkey in ARENA_CLASSES:
            per_class[bkey] = parsed_bucket

    if not all_cards and per_class:
        for bucket in per_class.values():
            for cid, st in bucket.items():
                if cid not in all_cards or st.num_games > all_cards[cid].num_games:
                    all_cards[cid] = st

    # Reconstruct 3-card Legendary Package Groups from `package_key_card_ids`
    pkg_members: dict[str, list[CardArenaStat]] = {}
    seen_pairs: set[tuple[str, str]] = set()
    for bucket in [all_cards, *per_class.values()]:
        for st in bucket.values():
            for pk in st.package_key_card_ids:
                pair = (pk, st.card_id)
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    pkg_members.setdefault(pk, []).append(all_cards.get(st.card_id, st))

    legendary_packages: dict[str, tuple[str, ...]] = {}
    for pk, members in pkg_members.items():
        if not members:
            continue
        ordered = sorted(members, key=lambda m: (-m.avg_copies_in_deck, m.card_id))
        if len(ordered) >= 3:
            legendary_packages[pk] = tuple(m.card_id for m in ordered[:3])
        elif len(ordered) == 2:
            # One of the two companion cards has 2 copies in the 3-card package
            legendary_packages[pk] = (ordered[0].card_id, ordered[0].card_id, ordered[1].card_id)
        elif len(ordered) == 1:
            # Single card repeated 3 times (e.g., 3x Wish or 3x Fireball)
            legendary_packages[pk] = (ordered[0].card_id, ordered[0].card_id, ordered[0].card_id)

    # Derive games-weighted class winrates and re-center around 50.0%
    raw_class_scores: list[tuple[float, int, int, str]] = []
    for cls in ARENA_CLASSES:
        c_rows = list((per_class.get(cls) or {}).values())
        tot_games = sum(r.num_games for r in c_rows)
        if tot_games > 0:
            weighted_wr = sum(r.win_rate * r.num_games for r in c_rows) / float(tot_games)
        else:
            weighted_wr = 50.0
        raw_class_scores.append((weighted_wr, tot_games, len(c_rows), cls))

    valid_means = [x[0] for x in raw_class_scores if x[1] > 0]
    mean_class_wr = (sum(valid_means) / len(valid_means)) if valid_means else 50.0
    raw_class_scores.sort(key=lambda item: item[0], reverse=True)

    class_tiers: dict[str, ClassArenaTier] = {}
    for rank_idx, (raw_wr, tot_games, card_cnt, cls) in enumerate(raw_class_scores, start=1):
        centered_wr = 50.0 + (raw_wr - mean_class_wr) if tot_games > 0 else 50.0
        hero_score = max(15.0, min(95.0, 50.0 + (centered_wr - 50.0) * 4.2))
        class_tiers[cls] = ClassArenaTier(
            hero_class=cls,
            name_zh=CLASS_ZH_LABELS.get(cls, cls),
            win_rate=centered_wr,
            raw_weighted_win_rate=raw_wr,
            score_100=hero_score,
            rank=rank_idx,
            sample_games=tot_games,
            card_count=card_cnt,
        )

    weighted_pool_wrs = [
        st.drawn_win_rate for st in all_cards.values() if st.num_games >= 50 and not st.package_only
    ] or [st.drawn_win_rate for st in all_cards.values()]
    median_wr, sigma_wr = _median_and_mad_sigma(weighted_pool_wrs)

    meta = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    period_raw = meta.get("meta_period_id")
    try:
        period_id = int(period_raw) if period_raw is not None else None
    except (TypeError, ValueError):
        period_id = None

    sel_params_raw = payload.get("selected_params")
    sel_params = (
        tuple(str(x) for x in sel_params_raw)
        if isinstance(sel_params_raw, list)
        else ()
    )

    return ArenaStatsSnapshot(
        all_cards=all_cards,
        per_class=per_class,
        pool_card_ids=frozenset(pool_ids),
        legendary_packages=legendary_packages,
        class_tiers=class_tiers,
        pool_median_drawn_wr=median_wr,
        pool_sigma_drawn_wr=sigma_wr,
        meta_period_id=period_id,
        selected_params=sel_params,
        fetched_at=float(fetched_at if fetched_at is not None else time.time()),
        source=source,
    )


def _download_gzip_json_bytes(url: str, timeout: float = 20.0) -> bytes:
    """Download `url` politely with gzip compression (`curl` primary for Cloudflare TLS, `urllib` fallback)."""
    curl_bin = shutil.which("curl")
    last_err: Optional[Exception] = None
    if curl_bin:
        try:
            proc = subprocess.run(
                [
                    curl_bin,
                    "-sS",
                    "-L",
                    "--compressed",
                    "--max-time",
                    str(max(5, int(timeout))),
                    "--max-filesize",
                    str(MAX_PAYLOAD_BYTES),
                    "-H",
                    "Accept: application/json",
                    url,
                ],
                capture_output=True,
                timeout=max(8.0, timeout + 4.0),
                check=False,
            )
            if proc.returncode == 0 and proc.stdout and proc.stdout.lstrip().startswith(b"{"):
                if len(proc.stdout) > MAX_PAYLOAD_BYTES:
                    raise ValueError("Arena stats payload exceeded safety byte cap")
                return proc.stdout
            if proc.stderr:
                last_err = RuntimeError(proc.stderr.decode("utf-8", errors="ignore").strip() or f"curl rc={proc.returncode}")
        except Exception as exc:
            last_err = exc

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "HearthStoneHelm/1.4 (+https://github.com/xingbofeng/HearthStoneHelm)",
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_PAYLOAD_BYTES + 1)
            if len(raw) > MAX_PAYLOAD_BYTES:
                raise ValueError("Compressed Arena stats payload exceeded safety byte cap")
            encoding = str(resp.headers.get("Content-Encoding") or "").lower()
            if "gzip" in encoding or raw[:2] == b"\x1f\x8b":
                with gzip.GzipFile(fileobj=_BytesReader(raw)) as gz:
                    uncompressed = gz.read(MAX_PAYLOAD_BYTES + 1)
                if len(uncompressed) > MAX_PAYLOAD_BYTES:
                    raise ValueError("Decompressed Arena stats payload exceeded safety byte cap")
                return uncompressed
            return raw
    except Exception as exc:
        if last_err is not None:
            raise RuntimeError(f"下载竞技场公开统计失败: {exc} (curl: {last_err})") from exc
        raise


class _BytesReader:
    """Minimal BytesIO wrapper for `gzip.GzipFile`."""

    def __init__(self, data: bytes) -> None:
        import io

        self._buf = io.BytesIO(data)

    def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)


class HsReplayArenaStatsFeed:
    """Thread-safe public Arena statistics manager with 24-hour disk cache and fail-soft offline mode."""

    def __init__(
        self,
        *,
        url: Optional[str] = None,
        cache_path: Optional[Path] = None,
        ttl_seconds: float = DEFAULT_CACHE_TTL_SECONDS,
        fetcher: Optional[Callable[[str], bytes]] = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.url = str(url or os.environ.get("HS_ARENA_STATS_URL") or DEFAULT_HSREPLAY_ARENA_URL).strip()
        default_cache = resolve_runtime_root() / "cache" / "hsreplay_arena_card_stats.json"
        self.cache_path = Path(cache_path).resolve() if cache_path is not None else default_cache
        self.ttl_seconds = max(60.0, float(ttl_seconds))
        self._fetcher = fetcher or _download_gzip_json_bytes
        self._clock = clock
        self._lock = threading.RLock()
        self._refresh_lock = threading.Lock()
        self._snapshot: Optional[ArenaStatsSnapshot] = None
        self.last_error: str = ""

    def load_from_payload(self, payload: dict[str, Any], *, source: str = "injected") -> ArenaStatsSnapshot:
        snap = parse_hsreplay_arena_payload(payload, fetched_at=self._clock(), source=source)
        if not snap.pool_card_ids:
            raise ValueError("Arena stats payload contained zero valid cards")
        with self._lock:
            self._snapshot = snap
            self.last_error = ""
        return snap

    def is_fresh(self, snapshot: ArenaStatsSnapshot) -> bool:
        return (self._clock() - snapshot.fetched_at) < self.ttl_seconds

    def snapshot(self, *, allow_network: bool = True) -> Optional[ArenaStatsSnapshot]:
        with self._lock:
            if self._snapshot is not None and self.is_fresh(self._snapshot):
                return self._snapshot

        cached_snap = self._try_read_disk_cache()
        if cached_snap is not None and self.is_fresh(cached_snap):
            with self._lock:
                self._snapshot = cached_snap
            return cached_snap

        if not allow_network:
            with self._lock:
                if cached_snap is not None:
                    self._snapshot = cached_snap
                return self._snapshot

        try:
            return self.refresh(force=True)
        except Exception:
            if cached_snap is not None:
                with self._lock:
                    self._snapshot = cached_snap
                return cached_snap
            with self._lock:
                return self._snapshot

    def refresh(self, *, force: bool = False) -> ArenaStatsSnapshot:
        with self._refresh_lock:
            if not force:
                existing = self.snapshot(allow_network=False)
                if existing is not None and existing.pool_card_ids and self.is_fresh(existing):
                    return existing
            try:
                raw_bytes = self._fetcher(self.url)
                decoded = json.loads(raw_bytes.decode("utf-8"))
                fetched_at = self._clock()
                snap = parse_hsreplay_arena_payload(decoded, fetched_at=fetched_at, source="network")
                if not snap.pool_card_ids:
                    raise ValueError("Arena stats payload contained zero valid cards")
                self._write_disk_cache(decoded, fetched_at)
                with self._lock:
                    self._snapshot = snap
                    self.last_error = ""
                return snap
            except Exception as exc:
                with self._lock:
                    self.last_error = f"{type(exc).__name__}: {exc}"
                raise

    def _try_read_disk_cache(self) -> Optional[ArenaStatsSnapshot]:
        try:
            if not self.cache_path.is_file():
                return None
            if self.cache_path.stat().st_size > MAX_PAYLOAD_BYTES:
                return None
            wrapper = json.loads(self.cache_path.read_text(encoding="utf-8"))
            if isinstance(wrapper, dict) and isinstance(wrapper.get("payload"), dict):
                cached_url = str(wrapper.get("url") or "").strip()
                if cached_url and cached_url != self.url:
                    return None
                fetched_at = float(wrapper.get("fetched_at") or self.cache_path.stat().st_mtime)
                payload = wrapper["payload"]
            elif isinstance(wrapper, dict) and isinstance(wrapper.get("data"), dict):
                fetched_at = float(self.cache_path.stat().st_mtime)
                payload = wrapper
            else:
                return None
            snap = parse_hsreplay_arena_payload(payload, fetched_at=fetched_at, source="cache")
            return snap if snap.pool_card_ids else None
        except Exception:
            return None

    def _write_disk_cache(self, payload: dict[str, Any], fetched_at: float) -> None:
        tmp = self.cache_path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.{time.time_ns()}.tmp")
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            envelope = {
                "fetched_at": fetched_at,
                "url": self.url,
                "payload": payload,
            }
            tmp.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.cache_path)
        except OSError:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

    def status_dict(self, *, allow_network: bool = False) -> dict[str, Any]:
        snap = self.snapshot(allow_network=allow_network)
        now = self._clock()
        if snap is None or not snap.pool_card_ids:
            return {
                "loaded": False,
                "source": "offline_fallback",
                "url": self.url,
                "card_count": 0,
                "package_count": 0,
                "meta_period_id": None,
                "updated_at": None,
                "cache_age_hours": None,
                "class_tiers": [],
                "last_error": self.last_error,
            }
        iso_time = datetime.fromtimestamp(snap.fetched_at, tz=timezone.utc).astimezone().isoformat(timespec="seconds")
        tiers_sorted = sorted(snap.class_tiers.values(), key=lambda t: t.rank)
        return {
            "loaded": True,
            "source": snap.source,
            "url": self.url,
            "card_count": len(snap.pool_card_ids),
            "package_count": len(snap.legendary_packages),
            "meta_period_id": snap.meta_period_id,
            "selected_params": list(snap.selected_params),
            "updated_at": iso_time,
            "cache_age_hours": round(max(0.0, (now - snap.fetched_at) / 3600.0), 2),
            "class_tiers": [t.to_dict() for t in tiers_sorted],
            "last_error": self.last_error,
        }


_DEFAULT_FEED: Optional[HsReplayArenaStatsFeed] = None
_DEFAULT_FEED_LOCK = threading.Lock()


def default_arena_stats_feed() -> HsReplayArenaStatsFeed:
    global _DEFAULT_FEED
    with _DEFAULT_FEED_LOCK:
        if _DEFAULT_FEED is None:
            _DEFAULT_FEED = HsReplayArenaStatsFeed()
        return _DEFAULT_FEED
