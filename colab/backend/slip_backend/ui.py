"""Builds ui.v1 blocks. Every number comes from the session's tool results, never from the model."""
import time
from .session import Session

LIVE_WINDOW_MS = 150 * 60 * 1000


def _now() -> int:
    return int(time.time() * 1000)


def pick_state(sel: dict, now_ms: int | None = None) -> str:
    """not_started, live, ended or suspended. A pick whose kickoff has passed counts as started."""
    now_ms = now_ms or _now()
    if not sel.get("available", True):
        return "suspended"
    st = sel.get("eventStatus", "unknown")
    if st in ("live", "ended"):
        return st
    ko = sel.get("kickoffMs")
    if ko is not None and ko <= now_ms:
        return "live" if now_ms - ko < LIVE_WINDOW_MS else "ended"
    return "not_started" if st == "not_started" else "unknown"


def _prob(sel: dict) -> float | None:
    p = sel.get("prediction")
    return p["probability"] if p and p.get("status") == "rated" else None


def row(sel: dict, now_ms: int | None = None) -> dict:
    return {"home": sel["homeTeam"], "away": sel["awayTeam"], "league": sel.get("league", ""), "kickoffWat": sel.get("kickoffWat"),
            "market": sel.get("marketName", ""), "pick": sel.get("label") or sel.get("pick", ""), "odds": sel["odds"],
            "status": pick_state(sel, now_ms), "probability": _prob(sel)}


def slip_card(session: Session, analysis: dict, now_ms: int | None = None) -> dict:
    slip = session.working_slip
    rows = [row(s, now_ms) for s in analysis["selections"]]
    block = {"type": "slip_card", "title": "Your slip", "code": slip.get("code") if slip else None, "selections": rows,
             "totalOdds": analysis["totalOdds"], "allWinChance": analysis.get("approximateAllRatedWinProbability"),
             "ratedCount": analysis["ratedCount"], "unratedCount": analysis["unratedCount"]}
    if analysis["unratedCount"]:
        block["note"] = "The chance covers rated picks only. Games marked not rated have no rating from us."
    return block


def code_card(code: dict) -> dict:
    return {"type": "code_card", "code": code["code"], "shareUrl": code.get("shareUrl"), "expires": code.get("expires"),
            "totalOdds": code.get("totalOdds"), "pickCount": code.get("pickCount")}


def matches_from_ratings(ratings: dict) -> dict:
    ms = [{"home": p["homeTeam"], "away": p["awayTeam"], "league": p.get("league", "Premier League"), "kickoffWat": _wat(p.get("kickoffMs")),
           "pHome": p["pHome"], "pDraw": p["pDraw"], "pAway": p["pAway"], "topPick": p.get("topPick")} for p in ratings["predictions"][:12]]
    return {"type": "matches_list", "title": "Premier League, our ratings", "matches": ms}


def matches_from_games(games: dict) -> dict:
    ms = [{"home": g["homeTeam"], "away": g["awayTeam"], "league": g.get("league", ""), "kickoffWat": g.get("kickoffWat"),
           "pHome": None, "pDraw": None, "pAway": None, "topPick": None} for g in games.get("games", [])[:12]]
    return {"type": "matches_list", "title": "Upcoming games", "matches": ms}


def _wat(ms: int | None) -> str | None:
    if not ms:
        return None
    from datetime import datetime, timedelta, timezone
    return (datetime.fromtimestamp(ms / 1000, timezone.utc) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:00.000+01:00")


def _brief(s: dict) -> dict:
    return {"home": s["homeTeam"], "away": s["awayTeam"], "pick": s.get("label") or s.get("pick", ""), "odds": s["odds"]}


def compare(before: dict, after: dict) -> dict:
    keys_after = {(s["eventId"], s["marketId"], s.get("specifier", ""), s["outcomeId"]) for s in after["selections"]}
    removed = [_brief(s) for s in before["selections"] if (s["eventId"], s["marketId"], s.get("specifier", ""), s["outcomeId"]) not in keys_after]
    kept = [_brief(s) for s in after["selections"]]
    return {"type": "compare", "before": {"count": len(before["selections"]), "totalOdds": before["totalOdds"]},
            "after": {"count": len(after["selections"]), "totalOdds": after["totalOdds"]}, "removed": removed, "kept": kept}


def choices(options: list[str]) -> dict:
    return {"type": "choices", "options": [{"label": o[:40], "send": o[:500]} for o in options[:4]]}


def warning(text: str) -> dict:
    return {"type": "warning", "text": text}
