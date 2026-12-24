"""Display labels shared by recorded presets and custom drafts."""

from __future__ import annotations

from engine import DRAFT_TEMPLATE_20


def team_abbr(name: str) -> str:
    low = name.lower()
    if "cloud9" in low:
        return "C9"
    if "flyquest" in low:
        return "FLY"
    if "100 thieves" in low:
        return "100T"
    if "team liquid" in low:
        return "TL"
    if "shopify" in low:
        return "SR"
    if "dignitas" in low:
        return "DIG"
    words = [w for w in name.replace("-", " ").split() if w]
    if len(words) >= 2:
        return "".join(w[0].upper() for w in words[:3])
    return name[:3].upper()


def build_pick_slot_labels(blue_has_fp: bool) -> dict[int, str]:
    """Map pick sequence number (7..20) -> exact side-aware pick slot label (B1, R1, R2, B2, ...)."""
    p_side = "B" if blue_has_fp else "R"
    s_side = "R" if blue_has_fp else "B"
    counts = {"B": 0, "R": 0}
    labels: dict[int, str] = {}
    for seq_n, act_type, actor in DRAFT_TEMPLATE_20:
        if act_type != "pick":
            continue
        side_char = p_side if actor == "P" else s_side
        counts[side_char] += 1
        labels[seq_n] = f"{side_char}{counts[side_char]}"
    return labels
