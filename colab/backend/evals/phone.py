"""A fake phone for evaluations: answers tool.request like the Android app would, with fixtures built around 'now'."""
import time


def sel(eid, home, away, league, lid, country, ko_ms, odds, label=None, market="1", mname="1X2", out="1", spec="", status=None, pred=None):
    from datetime import datetime, timedelta, timezone
    utc = datetime.fromtimestamp(ko_ms / 1000, timezone.utc)
    now = time.time() * 1000
    st = status or ("not_started" if ko_ms > now else "ended" if now - ko_ms > 150 * 60000 else "live")
    s = {"eventId": eid, "marketId": market, "specifier": spec, "outcomeId": out, "sportId": "sr:sport:1", "gameId": eid[-5:], "homeTeam": home, "awayTeam": away,
         "league": league, "leagueId": lid, "country": country, "kickoffMs": int(ko_ms), "kickoffUtc": utc.isoformat().replace("+00:00", ".000Z"),
         "kickoffWat": (utc + timedelta(hours=1)).isoformat().replace("+00:00", "") + ".000+01:00", "marketName": mname,
         "pick": {"1": "Home", "2": "Draw", "3": "Away"}.get(out, label or "Pick"), "label": label or {"1": f"{home} win", "2": "Draw", "3": f"{away} win"}.get(out, "Pick"),
         "odds": odds, "eventStatus": st, "matchStatus": {"not_started": "Not start", "live": "1st half", "ended": "Ended"}[st], "available": True}
    return s


def slip(code, picks):
    tot = 1.0
    for p in picks:
        tot *= p["odds"]
    return {"code": code, "bookmaker": "SportyBet", "status": "active", "deadlineMs": None, "deadlineUtc": None, "selections": picks, "totalOdds": round(tot, 2) if picks else 0}


HOUR = 3600 * 1000


def build_slips(real_pl: list[dict] | None = None) -> dict[str, dict]:
    """real_pl: upcoming predictions from the public route (real teams and kickoffs), used so ratings are real."""
    now = time.time() * 1000
    pl = "sr:tournament:17"
    ll = "sr:tournament:8"
    upcoming = []
    for i, p in enumerate((real_pl or [])[:3]):
        upcoming.append(sel(f"sr:match:7100000{i}", p["homeTeam"], p["awayTeam"], "Premier League", pl, "England", p["kickoffMs"], [1.9, 2.4, 1.6][i], out=["1", "3", "1"][i]))
    if len(upcoming) < 3:  # off-season or no data: synthetic fixtures, expected to be 'no rating'
        for i, (h, a) in enumerate([("Everton", "Fulham"), ("Brighton", "Leeds"), ("Wolves", "Brentford")][len(upcoming):]):
            upcoming.append(sel(f"sr:match:7200000{i}", h, a, "Premier League", pl, "England", now + (20 + i) * HOUR, [1.9, 2.4, 1.6][len(upcoming)]))
    ended = sel("sr:match:73000001", "Arsenal", "Chelsea", "Premier League", pl, "England", now - 5 * HOUR, 1.7)
    live = sel("sr:match:73000002", "Liverpool", "Spurs", "Premier League", pl, "England", now - 1 * HOUR, 1.55)
    laliga = sel("sr:match:73000003", "Real Madrid", "Sevilla", "LaLiga", ll, "Spain", now + 30 * HOUR, 1.45, label="Real Madrid win")
    over = sel("sr:match:73000004", "Barcelona", "Getafe", "LaLiga", ll, "Spain", now + 31 * HOUR, 1.35, label="Over 2.5", market="18", mname="Total", out="12", spec="total=2.5")
    seriea = sel("sr:match:73000005", "Inter", "Torino", "Serie A", "sr:tournament:23", "Italy", now + 29 * HOUR, 1.5, label="Inter win")
    long_picks = upcoming + [laliga, over, seriea] + [sel(f"sr:match:7400000{i}", f"Team{i}", f"Rival{i}", "Other League", "sr:tournament:99", "Spain", now + (40 + i) * HOUR, 1.8 + i * 0.1) for i in range(6)]
    return {
        "MIXED01": slip("MIXED01", upcoming[:2] + [ended, live, laliga]),
        "UPCOM01": slip("UPCOM01", upcoming + [laliga]),
        "NORATE1": slip("NORATE1", [laliga, over, seriea]),
        "LONG001": slip("LONG001", long_picks),
        "OTHER01": slip("OTHER01", [seriea, sel("sr:match:75000001", "Roma", "Lazio", "Serie A", "sr:tournament:23", "Italy", now + 26 * HOUR, 2.2)]),
        "ALLOLD1": slip("ALLOLD1", [ended, live]),
    }


class Phone:
    def __init__(self, slips: dict, fail_build: str | None = None, silent: bool = False):
        self.slips, self.fail_build, self.silent, self.requests, self.built = slips, fail_build, silent, [], 0

    def handle(self, name: str, args: dict):
        self.requests.append(name)
        if self.silent:
            return None
        if name == "load_code":
            code = args["code"].strip().upper()
            if code == "EXPIRED1":
                return {"ok": False, "error": {"code": "expired_code", "message": "expired"}}
            if code == "EMPTY01":
                return {"ok": True, "result": slip("EMPTY01", [])}
            if code in self.slips:
                return {"ok": True, "result": self.slips[code]}
            return {"ok": False, "error": {"code": "invalid_code", "message": "invalid"}}
        if name == "build_code":
            if self.fail_build:
                return {"ok": False, "error": {"code": self.fail_build, "message": "x"}}
            self.built += 1
            return {"ok": True, "result": {"code": f"NEWC{self.built:03d}", "shareUrl": f"https://www.sportybet.com/ng/?shareCode=NEWC{self.built:03d}", "expires": None, "rejected": []}}
        return {"ok": False, "error": {"code": "not_available", "message": "Browsing games is not available."}}
