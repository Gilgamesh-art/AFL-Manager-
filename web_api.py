"""Thin browser bridge for afl_sim_all_in_one.py. All football/game rules stay in the engine."""
import json
import random
import afl_sim_all_in_one as engine

STATE = None
LAST_RESULTS = []
LAST_FINALS = None


def _player(p):
    return {
        "name": p.get("name", "Unknown"), "position": p.get("archetype", ""),
        "age": p.get("age", 0), "height": p.get("height", 0),
        "overall": round(engine.overall(p), 1), "tag": engine.player_tag(p),
        "salary": p.get("salary", 0), "contract_years": p.get("contract_years", 0),
        "professionalism": engine.grade_letter(p.get("professionalism", 60)),
        "best_positions": [{"position": x[0], "rating": round(x[1], 1), "penalty": round(x[2], 1)}
                           for x in engine.best_positions(p, 3)],
    }


def _club(name):
    t = STATE["teams"][name]
    return {"name": name, "region": t.get("region", ""), "style": t["style"],
            "cohesion_seasons": t["seasons_under_style"],
            "cohesion_stage": engine.cohesion_stage_name(t["seasons_under_style"]),
            "cohesion_modifier": engine.cohesion_modifier(t["seasons_under_style"]),
            "record": f"{t['wins']}-{t['losses']}-{t['draws']}",
            "wins": t["wins"], "losses": t["losses"], "draws": t["draws"],
            "played": t["played"], "payroll": round(engine.payroll(t)),
            "coach_dev": round(engine.coach_dev(t), 2),
            "facilities": round(t.get("facilities", 1.0), 2),
            "training_slots": engine.training_slots(t),
            "roster_count": len(t["roster"])}


def _ladder():
    out = []
    for i, (name, t) in enumerate(engine.ladder(STATE), 1):
        out.append({"position": i, "club": name, "region": t.get("region", ""),
                    "style": t["style"], "wins": t["wins"], "losses": t["losses"],
                    "draws": t["draws"], "points": engine.ladder_points(t),
                    "percentage": round(engine.ladder_percentage(t), 1),
                    "is_user": name == STATE["human_team"]})
    return out


def _my_fixture():
    me = STATE["human_team"]
    r = STATE["round"]
    if r >= len(STATE["fixtures_by_round"]):
        return None
    home, away = next((h, a) for h, a in STATE["fixtures_by_round"][r] if me in (h, a))
    opp = away if home == me else home
    my = STATE["teams"][me]
    other = STATE["teams"][opp]
    sm = engine.style_matrix_value(my["style"], other["style"])
    slots = engine.select_slots(my["roster"], my["style"], my.get("forced_slots"))
    return {"round": r + 1, "rounds": len(STATE["fixtures_by_round"]),
            "opponent": opp, "opponent_region": other.get("region", ""),
            "opponent_style": other["style"], "venue": "HOME" if home == me else "AWAY",
            "home": home, "away": away, "style_edge": sm,
            "style_edge_text": "Your style has the edge" if sm > 0 else ("Their style has the edge" if sm < 0 else "Even matchup"),
            "cohesion_stage": engine.cohesion_stage_name(my["seasons_under_style"]),
            "cohesion_modifier": engine.cohesion_modifier(my["seasons_under_style"]),
            "record": f"{my['wins']}-{my['losses']}-{my['draws']}",
            "out_of_position": sum(1 for pos, p in slots if pos != p["archetype"]),
            "modifiers": [{"name": m, "category": engine.MODIFIER_CATEGORY[m],
                           "fit": engine.MODIFIER_SYNERGY[m][my['style']]} for m in engine.MODIFIER_NAMES],
            "clash_pairs": [["Flooding", "Press & Trap"], ["Sweeper Defence", "Intercept Defence"],
                            ["Flooding", "Sweeper Defence"], ["Flooding", "Intercept Defence"],
                            ["Press & Trap", "Sweeper Defence"], ["Press & Trap", "Intercept Defence"],
                            ["Corridor Attack", "Tempo Control"], ["Corridor Attack", "Long Down the Line"]]}


def snapshot():
    if STATE is None:
        return {"started": False}
    me = STATE["human_team"]
    mine = STATE["teams"][me]
    phase = "regular" if STATE["round"] < len(STATE["fixtures_by_round"]) else ("offseason" if LAST_FINALS else "finals")
    return {"started": True, "season": STATE["season"], "phase": phase,
            "club": _club(me), "fixture": _my_fixture(), "ladder": _ladder(),
            "history": STATE.get("history", []), "round": STATE["round"],
            "rounds": len(STATE["fixtures_by_round"]),
            "players": [_player(p) for p in sorted(mine["roster"], key=lambda q: -engine.overall(q))],
            "last_results": LAST_RESULTS, "finals": LAST_FINALS,
            "styles": engine.STYLES,
            "modifiers": [{"name": m, "category": engine.MODIFIER_CATEGORY[m],
                           "fit": engine.MODIFIER_SYNERGY[m][mine['style']]} for m in engine.MODIFIER_NAMES],
            "salary_cap": engine.SALARY_CAP}


def start_game(seed=2026, style="Chaos Ball"):
    global STATE, LAST_RESULTS, LAST_FINALS
    if style not in engine.STYLES:
        raise ValueError("Unknown playing style")
    random.seed(int(seed))
    STATE = engine.new_league(int(seed))
    STATE["human_team"] = next(n for n, t in STATE["teams"].items() if t["style"] == style)
    LAST_RESULTS, LAST_FINALS = [], None
    return snapshot()


def get_round_info():
    return snapshot()


def modifier_check(modifiers=None):
    mods = list(modifiers or [])
    conflict = engine.modifiers_conflict(mods)
    return {"conflict": conflict, "penalty": -10 if conflict else 0}


def play_round(modifiers=None):
    global LAST_RESULTS
    if STATE is None:
        raise ValueError("Start a game first")
    if STATE["round"] >= len(STATE["fixtures_by_round"]):
        raise ValueError("The home-and-away season is complete")
    mods = list(modifiers or [])
    if len(mods) > 2 or any(m not in engine.MODIFIER_NAMES for m in mods):
        raise ValueError("Choose no more than two valid tactical modifiers")
    _, results = engine.play_round(STATE, human_modifiers=mods)
    LAST_RESULTS = [{"home": h, "home_score": hp, "away": a, "away_score": ap,
                     "is_user_match": STATE["human_team"] in (h, a)} for h, hp, a, ap in results]
    return {"snapshot": snapshot(), "results": LAST_RESULTS,
            "round_complete": STATE["round"] >= len(STATE["fixtures_by_round"])}


def play_finals(modifiers=None):
    global LAST_FINALS
    if STATE is None or STATE["round"] < len(STATE["fixtures_by_round"]):
        raise ValueError("Complete the home-and-away season first")
    mods = list(modifiers or [])
    if len(mods) > 2 or any(m not in engine.MODIFIER_NAMES for m in mods):
        raise ValueError("Choose no more than two valid tactical modifiers")
    # The same selected pair is reused for every finals match involving the user's club.
    LAST_FINALS = engine.play_finals(STATE, get_mods=lambda home, away: mods, say=lambda *_: None)
    return snapshot()


def offseason_preview():
    if STATE is None or not LAST_FINALS:
        raise ValueError("Finish the finals first")
    t = STATE["teams"][STATE["human_team"]]
    expiring = sorted([p for p in t["roster"] if p.get("contract_years", 1) <= 1], key=lambda p: -engine.overall(p))
    return {"club": _club(STATE["human_team"]), "styles": engine.STYLES,
            "current_style": t["style"], "training_slots": engine.training_slots(t),
            "players": [_player(p) for p in sorted(t["roster"], key=lambda q: -engine.overall(q))],
            "expiring": [_player(p) for p in expiring],
            "payroll": round(engine.payroll(t)), "salary_cap": engine.SALARY_CAP,
            "history": STATE.get("history", []),
            "free_agency_note": "Contract renewals, free agency and cap lodgement are resolved by the original engine."}


def _offseason_ask(choices):
    training = list(choices.get("training", []))
    used = {"training": 0}
    def ask(prompt):
        if "Press Enter to stay" in prompt:
            return str(choices.get("style_choice", ""))
        if "Focus " in prompt:
            i = used["training"]
            used["training"] += 1
            return training[i] if i < len(training) else ""
        if "Type the numbers to cut" in prompt:
            if "let the game choose" in prompt:
                return str(choices.get("cap_cuts", ""))
            return str(choices.get("list_cuts", ""))
        if "Type the numbers to re-sign" in prompt:
            return str(choices.get("resign", ""))
        if "Type the numbers to bid" in prompt:
            return str(choices.get("free_agency", ""))
        return ""
    return ask


def preview_offseason(choices=None):
    """Run the deterministic engine off-season on a copy, so the user can inspect its numbered prompts first."""
    if STATE is None or not LAST_FINALS:
        raise ValueError("Finish the finals first")
    import copy
    trial = copy.deepcopy(STATE)
    log = []
    engine.off_season(trial, ask=_offseason_ask(choices or {}), say=log.append)
    return {"log": log, "next_season": trial["season"]}


def run_offseason(choices=None):
    global LAST_RESULTS, LAST_FINALS
    if STATE is None or not LAST_FINALS:
        raise ValueError("Finish the finals first")
    log = []
    engine.off_season(STATE, ask=_offseason_ask(choices or {}), say=log.append)
    LAST_RESULTS, LAST_FINALS = [], None
    return {"snapshot": snapshot(), "log": log}


def save_state():
    if STATE is None:
        raise ValueError("No game to save")
    return json.dumps({"version": 1, "state": STATE, "last_results": LAST_RESULTS,
                       "last_finals": LAST_FINALS, "random_state": random.getstate()}, separators=(",", ":"))


def load_state(payload):
    global STATE, LAST_RESULTS, LAST_FINALS
    data = json.loads(payload)
    if data.get("version") != 1 or "state" not in data:
        raise ValueError("This save is not compatible with this version")
    STATE = data["state"]
    LAST_RESULTS = data.get("last_results", [])
    LAST_FINALS = data.get("last_finals")
    def _tuplify(value):
        return tuple(_tuplify(x) for x in value) if isinstance(value, list) else value
    if data.get("random_state") is not None:
        random.setstate(_tuplify(data["random_state"]))
    return snapshot()


def reset_game():
    global STATE, LAST_RESULTS, LAST_FINALS
    STATE, LAST_RESULTS, LAST_FINALS = None, [], None
    return {"started": False}
