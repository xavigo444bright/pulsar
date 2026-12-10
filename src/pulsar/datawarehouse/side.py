"""旁路磁带：和 `data/tapes/` 里的研究主档分开。同键只留一份，不复制。

旁路根是 `data/warehouse/side/`。
短缓存仍在 `data/realtime/`，算旁路的短缓存分区。
非研究主档（美股小时、山寨小时、MES 小时、MNQ 日线）用 move 迁到旁路。
同键已经有文件就复用，不再复制一份。
研究主档仍是：美股日线、MES 日线、BTCUSDT 小时。
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from pulsar.sleeves import SLEEVES, SLEEVE_BY_ID, quote_timeframe

SIDE_ROOT = ("warehouse", "side")
DEPRECATED_DIR = "research_mining_trial_run"
SESSION_US = "America_New_York"
SESSION_UTC = "UTC"


def is_deprecated_archive(path: Path | str | None) -> bool:
    """试用残留不进数仓读路径。"""

    if path is None:
        return False
    return DEPRECATED_DIR in Path(path).parts


def default_session(sleeve_id: str) -> str:
    if sleeve_id == "crypto_spot":
        return SESSION_UTC
    return SESSION_US


def side_key(
    sleeve_id: str,
    symbol: str,
    timeframe: str,
    session: str | None = None,
) -> str:
    """资产线 + 品种 + 周期 + 时区/会话。"""

    sess = session or default_session(sleeve_id)
    name = str(symbol or "").strip().upper()
    return f"{sleeve_id}|{name}|{timeframe}|{sess}"


def is_research_primary(sleeve_id: str, symbol: str, timeframe: str) -> bool:
    """赛马和晋升用的那一份。旁路不收这些。"""

    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    if sleeve is None:
        return False
    if timeframe != quote_timeframe(sleeve_id):
        return False
    name = str(symbol or "").strip().upper()
    if sleeve_id == "us_equity":
        return bool(name)
    return name == str(sleeve.symbol).upper()


def sleeve_for_venue(venue: str) -> str | None:
    for sleeve in SLEEVES:
        if sleeve.market_id == venue:
            return sleeve.id
    return None


def _safe(text: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in str(text or ""))


def _root(data_dir: Path | str | None) -> Path | None:
    if data_dir is None:
        return None
    return Path(data_dir)


def side_file(
    data_dir: Path | str,
    sleeve_id: str,
    symbol: str,
    timeframe: str,
    session: str | None = None,
) -> Path:
    sess = _safe(session or default_session(sleeve_id))
    name = f"{_safe(symbol)}_{_safe(timeframe)}_{sess}.json"
    return Path(data_dir).joinpath(*SIDE_ROOT) / sleeve_id / name


def legacy_tape_file(data_dir: Path | str, venue: str, symbol: str, timeframe: str) -> Path:
    return Path(data_dir) / "tapes" / venue / f"{_safe(symbol)}_{_safe(timeframe)}.json"


def realtime_file(data_dir: Path | str, venue: str, symbol: str, timeframe: str) -> Path:
    return Path(data_dir) / "realtime" / venue / f"{_safe(symbol)}_{_safe(timeframe)}.json"


def _hit(
    *,
    key: str,
    path: Path,
    exists: bool,
    source: str,
    read_as_side: bool,
    research_primary: bool,
) -> dict[str, Any]:
    return {
        "key": key,
        "path": path,
        "exists": exists,
        "reused": exists,
        "source": source,
        "read_as_side": read_as_side,
        "research_primary": research_primary,
        "copied": False,
    }


def locate_side(
    data_dir: Path | str | None,
    sleeve_id: str,
    symbol: str,
    timeframe: str,
    *,
    session: str | None = None,
    partition: str = "historical",
) -> dict[str, Any]:
    """找同键已有文件。找到就复用，不复制。"""

    root = _root(data_dir)
    key = side_key(sleeve_id, symbol, timeframe, session)
    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    venue = sleeve.market_id if sleeve else ""
    primary = is_research_primary(sleeve_id, symbol, timeframe)
    if root is None or not venue:
        return _hit(
            key=key,
            path=Path(""),
            exists=False,
            source="missing",
            read_as_side=False,
            research_primary=primary,
        )
    side = side_file(root, sleeve_id, symbol, timeframe, session)
    legacy = legacy_tape_file(root, venue, symbol, timeframe)
    cached = realtime_file(root, venue, symbol, timeframe)
    if partition == "short_cache":
        return _hit(
            key=key,
            path=cached,
            exists=cached.is_file() and not is_deprecated_archive(cached),
            source="realtime",
            read_as_side=True,
            research_primary=False,
        )
    if primary:
        ok = legacy.is_file() and not is_deprecated_archive(legacy)
        return _hit(
            key=key,
            path=legacy,
            exists=ok,
            source="research_primary",
            read_as_side=False,
            research_primary=True,
        )
    if side.is_file() and not is_deprecated_archive(side):
        return _hit(
            key=key,
            path=side,
            exists=True,
            source="side",
            read_as_side=False,
            research_primary=False,
        )
    if legacy.is_file() and not is_deprecated_archive(legacy):
        return _hit(
            key=key,
            path=legacy,
            exists=True,
            source="tape_alias",
            read_as_side=True,
            research_primary=False,
        )
    if cached.is_file() and not is_deprecated_archive(cached):
        return _hit(
            key=key,
            path=cached,
            exists=True,
            source="realtime",
            read_as_side=True,
            research_primary=False,
        )
    return _hit(
        key=key,
        path=side,
        exists=False,
        source="side",
        read_as_side=False,
        research_primary=False,
    )


def claim_side(
    data_dir: Path | str | None,
    sleeve_id: str,
    symbol: str,
    timeframe: str,
    *,
    session: str | None = None,
    partition: str = "historical",
) -> dict[str, Any]:
    """同键已有则直接交还。没有才指出唯一该写入的路径。不下载、不复制。"""

    return locate_side(
        data_dir,
        sleeve_id,
        symbol,
        timeframe,
        session=session,
        partition=partition,
    )


def historical_write_path(
    data_dir: Path | str,
    venue: str,
    symbol: str,
    timeframe: str,
    legacy: Path,
) -> Path | None:
    """研究主档仍写 tapes。非主档同键已有则复用那一份，不另开。"""

    sleeve_id = sleeve_for_venue(venue)
    if sleeve_id is None or is_research_primary(sleeve_id, symbol, timeframe):
        return legacy
    if is_deprecated_archive(legacy):
        return None
    side = side_file(data_dir, sleeve_id, symbol, timeframe)
    if side.is_file() and not is_deprecated_archive(side):
        return side
    if legacy.is_file() and not is_deprecated_archive(legacy):
        return legacy
    found = locate_side(data_dir, sleeve_id, symbol, timeframe, partition="historical")
    if found["exists"] and found["source"] == "realtime":
        return None
    return side


def historical_read_paths(
    data_dir: Path | str,
    venue: str,
    symbol: str,
    timeframe: str,
    legacy: Path,
) -> list[Path]:
    """研究主档只读 tapes。非主档先读旁路，再读还没搬走的旧文件。不读短缓存。"""

    sleeve_id = sleeve_for_venue(venue)
    if sleeve_id is None or is_research_primary(sleeve_id, symbol, timeframe):
        paths = [legacy]
    else:
        side = side_file(data_dir, sleeve_id, symbol, timeframe)
        paths = []
        if side.is_file() and not is_deprecated_archive(side):
            paths.append(side)
        if legacy not in paths:
            paths.append(legacy)
    return [path for path in paths if not is_deprecated_archive(path)]


def _split_tape_name(filename: str) -> tuple[str, str] | None:
    if not str(filename).endswith(".json"):
        return None
    stem = filename[: -len(".json")]
    for timeframe in ("1h", "1d"):
        token = f"_{timeframe}"
        if stem.endswith(token) and len(stem) > len(token):
            symbol = stem[: -len(token)].strip()
            if symbol:
                return symbol, timeframe
    return None


def relocate_non_primary(data_dir: Path | str) -> list[dict[str, Any]]:
    """把研究目录里的非主档 move 到旁路。同键已有则复用，不复制。"""

    root = Path(data_dir)
    report: list[dict[str, Any]] = []
    for sleeve in SLEEVES:
        folder = root / "tapes" / sleeve.market_id
        if not folder.is_dir() or is_deprecated_archive(folder):
            continue
        for source in sorted(folder.glob("*.json")):
            if not source.is_file() or is_deprecated_archive(source):
                continue
            parsed = _split_tape_name(source.name)
            if parsed is None:
                continue
            symbol, timeframe = parsed
            if is_research_primary(sleeve.id, symbol, timeframe):
                continue
            dest = side_file(root, sleeve.id, symbol, timeframe)
            key = side_key(sleeve.id, symbol, timeframe)
            reused = dest.is_file() and not is_deprecated_archive(dest)
            if reused:
                if source.resolve() != dest.resolve():
                    source.unlink()
                moved = False
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source), str(dest))
                moved = True
            report.append(
                {
                    "key": key,
                    "sleeve_id": sleeve.id,
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "path": dest,
                    "moved": moved,
                    "reused": reused,
                    "copied": False,
                }
            )
    return report


def side_summary(data_dir: Path | str | None) -> dict[str, Any]:
    """旁路键有多少。不列文件，不读短缓存。"""

    root = _root(data_dir)
    n = 0
    if root is not None:
        folder = root.joinpath(*SIDE_ROOT)
        if folder.is_dir() and not is_deprecated_archive(folder):
            n = sum(
                1
                for path in folder.rglob("*.json")
                if path.is_file() and not is_deprecated_archive(path)
            )
    return {
        "n": n,
        "summary": f"约 {n} 个旁路键" if n else "—",
        "live_pull": False,
    }
