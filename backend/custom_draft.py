"""Validate a user-entered Fearless draft and analyze its current pick turn."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from draft_format import build_pick_slot_labels, team_abbr
from engine import DRAFT_TEMPLATE_20, INTERVENING_MAP, FearlessCommandEngine

Side = Literal["blue", "red"]
Role = Literal["TOP", "JGL", "MID", "BOT", "SUP"]


class CustomDraftRequest(BaseModel):
    my_team_id: str
    opp_team_id: str
    my_side: Side
    first_pick_side: Side
    my_wins: int = Field(default=0, ge=0, le=2)
    opp_wins: int = Field(default=0, ge=0, le=2)
    locked_prior: list[str] = Field(default_factory=list, max_length=60)
    # actions[i] is draft step i + 1; null means the ban was skipped
    actions: list[str | None] = Field(default_factory=list, max_length=20)
    role_overrides: dict[str, Role] = Field(default_factory=dict)
    focus_candidate: str | None = None
    n_rollouts: int = Field(default=5000, ge=500, le=10000)


def _invalid(message: str) -> HTTPException:
    return HTTPException(status_code=422, detail=message)


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def _build_timeline(
    seq: int, actions: list[str | None], mine_at: dict[int, bool], labels: dict[int, str], my_abbr: str, opp_abbr: str,
) -> list[dict[str, Any]]:
    """Last two picks, this turn, what the opponent does next, and our next pick (when there is one)."""
    kinds = {s: kind for s, kind, _ in DRAFT_TEMPLATE_20}

    def item(s: int, label: str, mine: bool, status: str, detail: str, champion: str | None = None) -> dict[str, Any]:
        abbr = my_abbr if mine else opp_abbr
        return {
            "seq": s, "slot_label": label, "team_abbr": abbr, "header": f"{abbr}/{label}",
            "detail": detail, "champion": champion, "status": status, "is_my_turn": mine,
        }

    done = [s for s in range(1, seq) if kinds[s] == "pick"][-2:]
    out = [item(s, labels[s], mine_at[s], "completed", actions[s - 1] or "", actions[s - 1]) for s in done]
    out.append(item(seq, labels[seq], True, "current", "PREVIEW"))

    next_mine = INTERVENING_MAP[seq][2]
    opp_steps = [s for s in range(seq + 1, next_mine or 21) if not mine_at[s]]
    picks = [s for s in opp_steps if kinds[s] == "pick"]
    bans = len(opp_steps) - len(picks)
    if opp_steps:
        detail = " + ".join(([_count(len(picks), "pick")] if picks else []) + ([_count(bans, "ban")] if bans else []))
        out.append(item(opp_steps[0], "+".join(labels[s] for s in picks) or "Bans", False, "upcoming_opp", detail))
    if next_mine:
        out.append(item(next_mine, labels[next_mine], True, "next_my_turn", "Next turn"))
    return out


def build_custom_payload(eng: FearlessCommandEngine, req: CustomDraftRequest) -> dict[str, Any]:
    for tid in (req.my_team_id, req.opp_team_id):
        if tid not in eng.team_latest_roster:
            raise HTTPException(status_code=404, detail=f"Unknown team: {tid}")
    if req.my_team_id == req.opp_team_id:
        raise _invalid("Choose two different teams.")

    known = {c.casefold(): c for c in eng.champ_games}

    def canonical(name: str) -> str:
        clean = " ".join(name.split())
        if not clean or len(clean) > 40:
            raise _invalid(f"Invalid champion name: {name[:40]!r}")
        return known.get(clean.casefold(), clean)

    # --- Validate locks and steps ---
    game_number = req.my_wins + req.opp_wins + 1
    used: dict[str, str] = {}  # casefolded champion -> where it was used

    def claim(champ: str, where: str) -> None:
        key = champ.casefold()
        if key in used:
            raise _invalid(f"{champ} is used twice: {used[key]} and {where}.")
        used[key] = where

    locked = [canonical(c) for c in req.locked_prior]
    for c in locked:
        claim(c, "earlier games")
    expected_locks = 10 * (game_number - 1)
    if len(locked) > expected_locks:
        raise _invalid(f"Game {game_number} can have at most {expected_locks} locked champions, got {len(locked)}.")

    seq = len(req.actions) + 1
    if seq > 20:
        raise _invalid("The draft is complete; there is no pick left to analyze.")

    i_pick_first = req.my_side == req.first_pick_side
    mine_at = {s: (actor == "P") == i_pick_first for s, _, actor in DRAFT_TEMPLATE_20}
    kinds = {s: kind for s, kind, _ in DRAFT_TEMPLATE_20}
    actions: list[str | None] = []
    bans: dict[bool, list[str]] = {True: [], False: []}
    picks: dict[bool, list[str]] = {True: [], False: []}
    for s, raw in enumerate(req.actions, 1):
        if raw is None:
            if kinds[s] == "pick":
                raise _invalid(f"Step {s} is a pick and cannot be skipped.")
            actions.append(None)
            continue
        champ = canonical(raw)
        claim(champ, f"step {s}")
        actions.append(champ)
        (picks if kinds[s] == "pick" else bans)[mine_at[s]].append(champ)
    if kinds[seq] != "pick" or not mine_at[seq]:
        owner = "your" if mine_at[seq] else "the opponent's"
        raise _invalid(f"Step {seq} is {owner} {kinds[seq]}. Analysis runs on your pick turns.")

    fixed: dict[str, Role] = {canonical(c): role for c, role in req.role_overrides.items()}
    for champ in fixed:
        if champ not in picks[True] and champ not in picks[False]:
            raise _invalid(f"{champ} has a role but has not been picked.")
    for side_picks in picks.values():
        roles = [fixed[c] for c in side_picks if c in fixed]
        if len(roles) != len(set(roles)):
            raise _invalid("Two champions on one team cannot share a role.")

    focus = canonical(req.focus_candidate) if req.focus_candidate else None
    if focus and focus.casefold() in used:
        raise _invalid(f"{focus} is no longer available.")

    # --- Analyze ---
    my_roster = eng.team_latest_roster[req.my_team_id]
    opp_roster = eng.team_latest_roster[req.opp_team_id]
    my_map = eng.assign_picks_to_roles_causal(my_roster, picks[True], fixed)
    opp_map = eng.assign_picks_to_roles_causal(opp_roster, picks[False], fixed)
    blue_first = req.first_pick_side == "blue"
    analysis = eng.analyze_decision_turn(
        my_tid=req.my_team_id,
        opp_tid=req.opp_team_id,
        my_roster=my_roster,
        opp_roster=opp_roster,
        seq=seq,
        game_number=game_number,
        my_wins=req.my_wins,
        opp_wins=req.opp_wins,
        my_is_blue=req.my_side == "blue",
        blue_has_first_pick=blue_first,
        locked_prior=set(locked),
        bans_now=set(bans[True]) | set(bans[False]),
        my_picks_map=my_map,
        opp_picks_map=opp_map,
        n_rollouts=req.n_rollouts,
        focus_candidate=focus,
    )

    warnings = []
    if len(locked) < expected_locks:
        warnings.append(f"Game {game_number} normally has {expected_locks} locked champions; you entered {len(locked)}.")
    entered = [*locked, *(a for a in actions if a), *([focus] if focus else [])]
    unseen = [c for c in entered if c.casefold() not in known]
    if unseen:
        warnings.append(f"No match history for: {', '.join(unseen)}. Check the spelling; estimates involving them are weak.")

    def team(tid: str, side: str, roster: dict[str, str]) -> dict[str, Any]:
        name = eng.team_name[tid]
        return {
            "id": tid, "name": name, "abbr": team_abbr(name), "side": side,
            "roster_names": {r: eng.player_name.get(pid, pid) for r, pid in roster.items()},
            "elo": round(eng.team_elo[tid], 1),
        }

    my_team = team(req.my_team_id, req.my_side, my_roster)
    opp_team = team(req.opp_team_id, "red" if req.my_side == "blue" else "blue", opp_roster)
    return {
        "my_team": my_team,
        "opp_team": opp_team,
        "blue_has_first_pick": blue_first,
        "locked_prior": sorted(locked),
        "bans_my": bans[True],
        "bans_opp": bans[False],
        "my_picks_map": my_map,
        "opp_picks_map": opp_map,
        "turn_timeline": _build_timeline(
            seq, actions, mine_at, build_pick_slot_labels(blue_first), my_team["abbr"], opp_team["abbr"]
        ),
        "analysis": analysis,
        "warnings": warnings,
    }
