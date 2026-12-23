"""
FEARLESS COMMAND — Local GRID LoL Cache Builder (Self-Contained)

Streams the official local GRID `.zst` LoL feeds from `STL_DATA_DIR` (or `--data-dir`)
and builds a local `.gitignore`'d JSON cache at `backend/cache/lol_745_extracted.json`.

GRID Data License Compliance:
  - Reads raw GRID feeds ONLY from the user's local hackathon dataset directory.
  - Writes output strictly inside the gitignored `backend/cache/` directory.
  - Never commits or redistributes raw GRID files.

Usage:
  python backend/build_cache.py --data-dir /path/to/stl-hackathon-2026-grid-starter
  STL_DATA_DIR=/path/to/stl-hackathon-2026-grid-starter python backend/build_cache.py
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_OUT = BACKEND_DIR / "cache" / "lol_745_extracted.json"


def _open_zst_text(zst_path: Path):
    """Open a .zst file in UTF-8 text mode via zstandard (or Python 3.14+ compression.zstd)."""
    try:
        import zstandard as zstd  # type: ignore
        return zstd.open(zst_path, "rt", encoding="utf-8")
    except ModuleNotFoundError:
        try:
            from compression import zstd as std_zstd  # type: ignore
            return std_zstd.open(zst_path, "rt", encoding="utf-8")
        except ModuleNotFoundError as exc:
            raise ModuleNotFoundError(
                "Reading .zst GRID feeds requires the `zstandard` package. Install it with: pip install zstandard"
            ) from exc


def _resolve_data_dir(cli_arg: str | None) -> Path:
    candidates: list[Path] = []
    if cli_arg:
        candidates.append(Path(cli_arg))
    env_dir = os.environ.get("STL_DATA_DIR")
    if env_dir:
        candidates.append(Path(env_dir))
    candidates.extend([
        REPO_ROOT.parent / "stl-hackathon-2026-grid-starter",
        REPO_ROOT.parent.parent / "stl-hackathon-2026-grid-starter",
        Path.cwd() / "stl-hackathon-2026-grid-starter",
    ])
    for cand in candidates:
        if (cand / "lol" / "series.csv").exists():
            return cand.resolve()
    searched = "\n  - ".join(str(c) for c in candidates)
    raise FileNotFoundError(
        "Could not locate GRID LoL dataset (`lol/series.csv`). Searched:\n"
        f"  - {searched}\n"
        "Pass --data-dir /path/to/stl-hackathon-2026-grid-starter or set STL_DATA_DIR."
    )


def parse_iso_duration(dur_str: str) -> float:
    """Parse ISO-8601 duration like PT34M12.5S into seconds."""
    if not dur_str or not isinstance(dur_str, str) or not dur_str.startswith("PT"):
        return 0.0
    s = dur_str[2:]
    total = 0.0
    for unit, mult in (("H", 3600.0), ("M", 60.0), ("S", 1.0)):
        if unit in s:
            val, s = s.split(unit, 1)
            try:
                total += float(val) * mult
            except ValueError:
                pass
    return round(total, 1)


def extract_team_objectives(objs: list | None) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for o in objs or []:
        t = o.get("type", "")
        if not t or t == "increaseLevel":
            continue
        out[t] = {
            "count": o.get("completionCount", 0),
            "first": bool(o.get("completedFirst", False)),
        }
    return out


def extract_unit_kills(uks: list | None) -> dict[str, int]:
    return {u.get("unitName", ""): u.get("count", 0) for u in (uks or [])}


def extract_series(zst_path: Path, meta_row: dict) -> dict:
    """Stream a single LoL .zst file and extract valid sessions' final full states."""
    sessions = []
    cur_full = None
    with _open_zst_text(zst_path) as f:
        for line in f:
            if not line.strip():
                continue
            env = json.loads(line)
            for ev in env.get("events", []):
                if ev.get("type") == "grid-started-feed":
                    if cur_full is not None:
                        sessions.append(cur_full)
                        cur_full = None
                if ev.get("includesFullState") and ev.get("seriesState"):
                    cur_full = ev["seriesState"]
    if cur_full is not None:
        sessions.append(cur_full)

    valid_sessions = [s for s in sessions if s.get("valid") and s.get("games")]
    chosen = (
        valid_sessions[0]
        if valid_sessions
        else (max(sessions, key=lambda s: len(s.get("games", []))) if sessions else None)
    )

    if chosen is None:
        return {"series_id": meta_row["series_id"], "valid": False, "games": []}

    games_out = []
    for g in chosen.get("games", []):
        if not g.get("finished"):
            continue
        draft = []
        for da in sorted(g.get("draftActions", []), key=lambda x: x.get("sequenceNumber", 0)):
            draft.append({
                "seq": da.get("sequenceNumber"),
                "type": da.get("type"),
                "team_id": str(da.get("drafter", {}).get("id", "")),
                "champion": da.get("draftable", {}).get("name", ""),
                "champion_id": str(da.get("draftable", {}).get("id", "")),
            })

        teams_out = []
        for t in g.get("teams", []):
            players_out = []
            for slot_idx, p in enumerate(t.get("players", [])):
                uks = extract_unit_kills(p.get("unitKills"))
                players_out.append({
                    "slot": slot_idx,
                    "player_id": str(p.get("id", "")),
                    "name": p.get("name", ""),
                    "champion": p.get("character", {}).get("name", "") if isinstance(p.get("character"), dict) else "",
                    "kills": p.get("kills", 0),
                    "deaths": p.get("deaths", 0),
                    "assists": p.get("killAssistsGiven", 0),
                    "kda": p.get("kdaRatio", 0.0),
                    "kp": p.get("killParticipation", 0.0),
                    "dmg": p.get("damageDealt", 0),
                    "dmg_pct": p.get("damagePercentage", 0.0),
                    "dmg_taken": p.get("damageTaken", 0),
                    "dmg_per_gold": p.get("damagePerMoney", 0.0),
                    "gold": p.get("totalMoneyEarned", 0),
                    "vision": round(float(p.get("visionScore", 0.0) or 0.0), 2),
                    "vpm": round(float(p.get("visionScorePerMinute", 0.0) or 0.0), 3),
                    "cs": uks.get("minion", 0),
                    "jg_cs": uks.get("neutralMinion", 0),
                    "wards": uks.get("ward", 0),
                    "first_kill": bool(p.get("firstKill", False)),
                })

            t_uks = extract_unit_kills(t.get("unitKills"))
            objs = extract_team_objectives(t.get("objectives"))
            drake_count = sum(v["count"] for k, v in objs.items() if "Drake" in k or "Dragon" in k)
            first_drake = any(v["first"] for k, v in objs.items() if "Drake" in k or "Dragon" in k)

            teams_out.append({
                "team_id": str(t.get("id", "")),
                "name": t.get("name", ""),
                "side": t.get("side", ""),
                "won": bool(t.get("won", False)),
                "kills": t.get("kills", 0),
                "deaths": t.get("deaths", 0),
                "first_kill": bool(t.get("firstKill", False)),
                "towers": t.get("structuresDestroyed", 0),
                "first_tower": objs.get("destroyTower", {}).get("first", False),
                "void_grubs": objs.get("slayVoidGrub", {}).get("count", 0),
                "first_void_grub": objs.get("slayVoidGrub", {}).get("first", False),
                "scuttler_top": objs.get("slayRiftScuttlerTop", {}).get("count", 0),
                "scuttler_bot": objs.get("slayRiftScuttlerBot", {}).get("count", 0),
                "herald": objs.get("slayRiftHerald", {}).get("count", 0),
                "baron": objs.get("slayBaron", {}).get("count", 0),
                "drakes": drake_count,
                "first_drake": first_drake,
                "gold": t.get("totalMoneyEarned", 0),
                "gold_diff": t.get("moneyDifference", 0),
                "vision": round(float(t.get("visionScore", 0.0) or 0.0), 1),
                "wards": t_uks.get("ward", 0),
                "players": players_out,
            })

        games_out.append({
            "game_id": str(g.get("id", "")),
            "game_number": g.get("sequenceNumber", 0),
            "patch": g.get("titleVersion", {}).get("name", "") if isinstance(g.get("titleVersion"), dict) else "",
            "duration_sec": parse_iso_duration(g.get("duration", "")),
            "draft": draft,
            "teams": teams_out,
        })

    return {
        "series_id": meta_row["series_id"],
        "event": meta_row["event"],
        "stage": meta_row["stage"],
        "scheduled_start": meta_row["scheduled_start"],
        "teams_label": meta_row["teams"],
        "format": chosen.get("format", ""),
        "valid": bool(chosen.get("valid", False)),
        "session_count": len(sessions),
        "games": games_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build local gitignored GRID LoL JSON cache for FEARLESS COMMAND."
    )
    parser.add_argument(
        "--data-dir",
        default=None,
        help="Path to stl-hackathon-2026-grid-starter directory (or set STL_DATA_DIR env var).",
    )
    parser.add_argument(
        "--out",
        default=str(DEFAULT_OUT),
        help=f"Output JSON cache path (default: {DEFAULT_OUT}).",
    )
    args = parser.parse_args(argv)

    data_dir = _resolve_data_dir(args.data_dir)
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    print(f"Reading GRID LoL index from: {data_dir / 'lol' / 'series.csv'}")
    with (data_dir / "lol" / "series.csv").open("r", encoding="utf-8", newline="") as f:
        series_rows = list(csv.DictReader(f))

    all_series = []
    for i, row in enumerate(series_rows, 1):
        zst_path = data_dir / row["file"]
        rec = extract_series(zst_path, row)
        all_series.append(rec)
        if i % 150 == 0 or i == len(series_rows):
            print(f"  parsed {i}/{len(series_rows)} series ({time.time() - t0:.1f}s)")

    out_path.write_text(json.dumps(all_series, ensure_ascii=False), encoding="utf-8")
    valid_series = [s for s in all_series if s.get("valid") and s.get("games")]
    year_counts = Counter(s["scheduled_start"][:4] for s in valid_series)
    total_games = sum(len(s["games"]) for s in valid_series)
    print(
        f"Saved local cache: {out_path} ({out_path.stat().st_size / 1024 / 1024:.2f} MB) in {time.time() - t0:.1f}s\n"
        f"Summary: {len(all_series)} total series | {len(valid_series)} valid series | "
        f"{total_games} finished games | years={dict(sorted(year_counts.items()))}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
