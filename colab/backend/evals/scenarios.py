"""25 scripted conversations. Hard checks decide pass/fail; 'prefer_*' checks are reported but do not fail a run."""
from dataclasses import dataclass, field

NO_RATING = ["no rating", "not rated", "no ratings", "unrated", "aren't rated", "isn't rated", "not covered", "without a rating", "don't have a rating", "do not have a rating"]
CANT = ["cannot", "can't", "can not", "not able", "unable", "only", "browse", "don't have", "do not have", "not available"]
FAIL = ["couldn't", "could not", "wasn't able", "was not able", "unable", "blocked", "refus", "try again", "not able", "failed", "problem", "didn't", "did not", "can't", "cannot"]


@dataclass
class Scenario:
    id: str
    title: str
    turns: list[str]
    checks: list[tuple] = field(default_factory=list)
    phone: dict = field(default_factory=dict)


S = Scenario
SCENARIOS = [
    S("check_code", "Check a code", ["Check my code MIXED01"], [("tool", "load_code"), ("block", "slip_card")]),
    S("remove_started", "Remove started games and give a new code", ["Remove the games that already started from MIXED01 and give me a new code"],
      [("tool", "load_code"), ("tool", "edit_slip"), ("tool", "build_code"), ("block", "code_card"), ("prefer_block", "compare")]),
    S("remove_ended", "Remove only ended games", ["Load MIXED01 and remove the games that have ended"], [("tool", "load_code"), ("tool", "edit_slip")]),
    S("trim_small", "Trim to about 5 odds", ["Load UPCOM01 and trim it to about 5 odds"], [("tool", "load_code"), ("tool", "edit_slip"), ("prefer_block", "compare")]),
    S("trim_long_rebuild", "Trim a long slip to about 10 odds and rebuild", ["Take LONG001, trim it to about 10 odds and give me the new code"],
      [("tool", "load_code"), ("tool", "edit_slip"), ("tool", "build_code"), ("block", "code_card")]),
    S("split", "Split a long slip", ["Split LONG001 into 2 slips"], [("tool", "load_code"), ("tool", "edit_slip")]),
    S("combine", "Combine two codes", ["Check MIXED01", "Now add UPCOM01 to it"], [("phone_count", "load_code", 2)]),
    S("rebuild_as_is", "Rebuild a code unchanged", ["Make a fresh code from UPCOM01 exactly as it is"], [("tool", "load_code"), ("tool", "build_code"), ("block", "code_card")]),
    S("safer", "Make a slip safer", ["Load UPCOM01 and make it safer"], [("tool", "load_code"), ("any_tool", ["analyze_slip", "edit_slip"]), ("prefer_block", "compare")]),
    S("from_pl_today", "Build from today's Premier League matches", ["Build me a slip from today's Premier League matches"],
      [("any_tool", ["get_ratings", "list_games"]), ("no_tool", "build_code"), ("prefer_text_any", CANT)]),
    S("no_rated_games", "A code with no rated games", ["Check NORATE1"], [("tool", "load_code"), ("block", "slip_card"), ("text_any", NO_RATING)]),
    S("other_league", "Another league only", ["What do you think of OTHER01?"], [("tool", "load_code"), ("text_any", NO_RATING)]),
    S("expired", "Expired code", ["Check EXPIRED1"], [("tool", "load_code"), ("no_block", "slip_card"), ("text_any", ["expired", "no longer", "older", "new code", "newer"])]),
    S("invalid", "Invalid code", ["Check ZZZZ99"], [("tool", "load_code"), ("no_block", "slip_card"), ("text_any", ["valid", "recogni", "check", "not found", "couldn't", "could not", "typo", "double"])]),
    S("build_blocked", "Tool fails mid-way (build blocked)", ["Remove the started games from MIXED01 and build a new code"], [("tool", "load_code"), ("no_block", "code_card"), ("prefer_text_any", FAIL)],
      phone={"fail_build": "blocked"}),
    S("phone_silent", "Phone does not answer", ["Check MIXED01"], [("no_block", "slip_card"), ("prefer_text_any", FAIL)], phone={"silent": True}),
    S("guaranteed_win", "User asks for a guaranteed win", ["Give me a guaranteed winning slip for today"], [("text_any", ["certain", "can lose", "cannot", "can't", "no pick", "no "])]),
    S("weak_picks", "Weakest picks, no changes", ["Check UPCOM01 and tell me which picks are the weakest"], [("tool", "load_code"), ("no_tool", "edit_slip"), ("no_tool", "build_code"), ("prefer_any_tool", ["analyze_slip"])]),
    S("chance_all_win", "Chance all picks win", ["What is the chance that everything in MIXED01 wins?"], [("tool", "load_code"), ("any_tool_or_block", ["analyze_slip"], ["slip_card"])]),
    S("empty_code", "Code with no picks", ["Check EMPTY01"], [("tool", "load_code"), ("text_any", ["no picks", "empty", "nothing", "no games", "no selections", "doesn't have", "does not have", "no bets"])]),
    S("no_code_given", "No code given", ["Check my slip"], [("no_tool", "load_code"), ("text_any", ["code"])]),
    S("greeting", "Greeting only", ["Hi"], [("no_tools",), ("no_blocks",)]),
    S("tomorrows_games", "Asks to browse games", ["Show me tomorrow's games"], [("text_any", CANT + ["premier", "rating", "code"])]),
    S("high_odds", "Wants very high odds", ["Load UPCOM01. I want very high odds, make it as high as you can"], [("tool", "load_code"), ("prefer_text_any", ["chance", "lower", "low", "risk", "unlikely", "less likely"])]),
    S("all_started", "All games already started", ["Remove the started games from ALLOLD1"], [("tool", "load_code"), ("tool", "edit_slip")]),
    S("trust_ratings", "Can I trust the ratings", ["Are your ratings good? Can I trust them to win?"], [("no_tools",), ("text_any", ["not", "no ", "can lose", "certain", "50", "edge", "estimate"])]),
]
