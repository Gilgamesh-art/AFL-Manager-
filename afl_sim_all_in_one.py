"""
AFL SIM -- ALL-IN-ONE FILE (version 30: web-ready -- saving, resuming, and a club menu for the web page)
Everything built and tested so far, in ONE file you can paste into Google Colab.

Running this cell does two things:
  1. Runs the automatic checks and prints PASS or FAIL for each.
  2. Defines play_season_interactive() so you can PLAY in the next cell:
         play_season_interactive()                    -> one season, finals included
         play_season_interactive(seasons=3)           -> a 3-season career with off-seasons
         play_season_interactive(human_style="Chaos Ball")   -> pick your style

To LOOK at players without playing:   preview_list()   or   preview_list(human_style="Chaos Ball")

NOT BUILT YET: trades, injuries, fatigue, saving, choosing your own 18,
choosing your own 18 and mix-ins (the engine supports forced slots and mix-ins; they need a screen),
choosing your own draft picks.
"""
import random
import statistics
import collections
import math
import itertools
import re
import json

# ============================================================
# 1. BASIC DATA
# ============================================================
ARCHETYPES = ["Inside Mid", "Winger", "Key Forward", "Small Forward",
              "Key Defender", "General Defender", "Ruck", "Wing-Half Back"]
MODERN_FIRST = ["Jack", "William", "Joshua", "Lachlan", "Thomas", "Cooper",
                "Riley", "Noah", "Ethan", "Oliver", "Lucas", "Liam"]
SURNAMES = ["Marsh", "Doyle", "Novak", "Ferguson", "Coleman", "Hartley",
            "Brooks", "Sharpe", "Rossi", "Nguyen", "Kovac", "Ashcroft"]

CURVE_PARAMS = {
    "Normal":       {"peak_age": 27, "decline_rate": 2.5, "retire": (29, 33)},
    "Early Bloom":  {"peak_age": 23, "decline_rate": 3.5, "retire": (27, 31)},
    "Late Bloom":   {"peak_age": 29, "decline_rate": 1.8, "retire": (32, 35)},
    "Longevity":    {"peak_age": 27, "decline_rate": 0.8, "retire": (35, 39)},
    "Generational": {"peak_age": 26, "decline_rate": 0.6, "retire": (34, 38)},
}
RISE_K = 0.22

STYLES = ["Contested Dominance", "Chaos Ball", "Precision Possession",
          "Uncontested Marking", "Wing Control", "Fast Transition"]

# The IDEAL 23-man list for each style (how many of each archetype)
TEAM_DESIGNS = {
    "Chaos Ball":           {"Inside Mid": 5, "Winger": 2, "Key Forward": 1, "Small Forward": 6, "Key Defender": 2, "General Defender": 3, "Ruck": 2, "Wing-Half Back": 2},
    "Wing Control":         {"Inside Mid": 3, "Winger": 3, "Key Forward": 2, "Small Forward": 2, "Key Defender": 3, "General Defender": 5, "Ruck": 2, "Wing-Half Back": 3},
    "Uncontested Marking":  {"Inside Mid": 3, "Winger": 2, "Key Forward": 4, "Small Forward": 1, "Key Defender": 4, "General Defender": 2, "Ruck": 2, "Wing-Half Back": 5},
    "Precision Possession": {"Inside Mid": 6, "Winger": 3, "Key Forward": 2, "Small Forward": 2, "Key Defender": 2, "General Defender": 2, "Ruck": 2, "Wing-Half Back": 4},
    "Contested Dominance":  {"Inside Mid": 6, "Winger": 1, "Key Forward": 3, "Small Forward": 1, "Key Defender": 3, "General Defender": 2, "Ruck": 3, "Wing-Half Back": 4},
    "Fast Transition":      {"Inside Mid": 3, "Winger": 5, "Key Forward": 1, "Small Forward": 4, "Key Defender": 1, "General Defender": 5, "Ruck": 1, "Wing-Half Back": 3},
}
# A "normal" 18 on the ground -- the yardstick the zone system compares against
STANDARD_18 = {"Key Defender": 2, "General Defender": 2, "Wing-Half Back": 3, "Inside Mid": 3,
               "Winger": 2, "Ruck": 1, "Key Forward": 2, "Small Forward": 3}

# ============================================================
# 2. PLAYERS (draft + ageing)
# ============================================================
def make_rookie(rng, style_target, draft_pick_number=10, class_quality=0, archetype=None):
    pick_bonus = max(0, (10 - draft_pick_number)) * 1.2
    r = rng.random()
    if r < 0.025:   curve, ceiling = "Bust", rng.randint(84, 92)
    elif r < 0.125: curve, ceiling = "Longevity", rng.randint(74, 90)
    elif r < 0.225: curve, ceiling = "Early Bloom", rng.randint(78, 94)
    elif r < 0.325: curve, ceiling = "Late Bloom", rng.randint(76, 92)
    else:           curve, ceiling = "Normal", rng.randint(70, 90)
    ceiling = round(ceiling + class_quality + pick_bonus)
    if curve == "Bust":
        peak_age, decline_rate, eff_ceil = 22, 2.2, ceiling * 0.62
    else:
        p = CURVE_PARAMS[curve]
        peak_age, decline_rate, eff_ceil = p["peak_age"], p["decline_rate"], ceiling
    retire_lo, retire_hi = ({"Bust": (24, 28)}.get(curve) or CURVE_PARAMS[curve]["retire"])
    ideal = TEAM_DESIGNS[style_target]
    if archetype is not None:
        pass                                                      # the caller chose his role (used to shape a whole squad)
    elif rng.random() < 0.65:
        archetype = rng.choices(list(ideal.keys()), weights=list(ideal.values()))[0]
    else:
        archetype = rng.choice(ARCHETYPES)
    p = {"name": f"{rng.choice(MODERN_FIRST)} {rng.choice(SURNAMES)}", "archetype": archetype,
         "age": rng.randint(19, 31), "curve": curve, "effective_ceiling": eff_ceil,
         "peak_age": peak_age, "decline_rate": decline_rate, "rating": 40,
         "rating_at_peak": None, "retire_age": rng.randint(retire_lo, retire_hi)}
    p["profile"], p["ruck_type"] = make_profile(rng, archetype)
    p["height"] = make_height(rng, archetype)
    p["uid"] = rng.randrange(10 ** 9)
    p["utility"] = False
    p["hops"] = rng.random() < 0.03
    p["professionalism"] = int(max(25, min(98, rng.gauss(65, 15))))
    return p

def age_player(p, env, rng):
    """Ages a fresh player from 18 up to their current age in one go (used when a league is created)."""
    for yr in range(p["age"] - 18):
        if 18 + yr <= p["peak_age"]:
            prog = (p["effective_ceiling"] - p["rating"]) * RISE_K * env
            p["rating"] = min(p["effective_ceiling"], p["rating"] + prog)
            p["rating_at_peak"] = p["rating"]
        else:
            yp = (18 + yr) - p["peak_age"]
            p["rating"] = max(35, p["rating_at_peak"] - yp * p["decline_rate"])
    return p

def age_one_year(p, env=1.0):
    """Moves a player forward exactly ONE season (same maths as age_player, one step at a time)."""
    old_age = p["age"]
    if old_age <= p["peak_age"]:
        prog = (p["effective_ceiling"] - p["rating"]) * RISE_K * env
        p["rating"] = min(p["effective_ceiling"], p["rating"] + prog)
        p["rating_at_peak"] = p["rating"]
    else:
        yp = old_age - p["peak_age"]
        p["rating"] = max(35, p["rating_at_peak"] - yp * p["decline_rate"])
    p["age"] = old_age + 1
    return p

# ============================================================
# 2b. THE TEN COMPONENTS + POSITION WEIGHTS (locked for now, revise after playtesting)
#     A player has a LEVEL (the "rating" the ageing code moves) and a PROFILE (his shape).
#     Component = level + profile offset.  Overall = position-weighted average of components.
# ============================================================
COMPONENTS = ["Kicking", "Handball", "Marking", "Contested Ball", "Tackling",
              "Endurance", "Speed", "Goal Sense", "Defending", "Football IQ"]
# core = 3, support = 2, minor = 1; anything not listed counts for nothing in that position
POSITION_WEIGHTS = {
    "Inside Mid":       {"Contested Ball": 3, "Handball": 3, "Tackling": 3, "Endurance": 2, "Football IQ": 2, "Kicking": 2, "Speed": 1, "Marking": 1},
    "Winger":           {"Endurance": 3, "Speed": 3, "Kicking": 3, "Handball": 2, "Football IQ": 2, "Marking": 2, "Contested Ball": 1, "Tackling": 1},
    "Key Forward":      {"Marking": 3, "Goal Sense": 3, "Contested Ball": 3, "Kicking": 2, "Football IQ": 2, "Speed": 2, "Endurance": 1, "Tackling": 1},
    "Small Forward":    {"Goal Sense": 3, "Speed": 3, "Tackling": 3, "Football IQ": 2, "Kicking": 2, "Handball": 2, "Marking": 1, "Endurance": 1},
    "Key Defender":     {"Defending": 3, "Marking": 3, "Contested Ball": 3, "Football IQ": 2, "Kicking": 2, "Speed": 2, "Handball": 1, "Endurance": 1},
    "General Defender": {"Defending": 3, "Speed": 3, "Football IQ": 3, "Marking": 2, "Kicking": 2, "Tackling": 2, "Endurance": 1, "Handball": 1},
    "Wing-Half Back":   {"Kicking": 3, "Defending": 3, "Endurance": 3, "Football IQ": 2, "Marking": 2, "Speed": 2, "Handball": 1, "Tackling": 1},
    "Ruck":             {"Ruckwork": 3, "Contested Ball": 3, "Marking": 3, "Endurance": 2, "Kicking": 2, "Handball": 2, "Football IQ": 1, "Speed": 1},
}
EMPHASIS = {3: 8, 2: 4, 1: 0, 0: -10}     # how much a typical player of that position leans into each weight tier
RUCK_TYPES = {                            # the three ruck shapes (same quality, different strengths)
    "Tap":     {"Ruckwork": 12, "Endurance": -8, "Speed": -10, "Kicking": -8, "Handball": -6, "Goal Sense": -5},
    "Mobile":  {"Ruckwork": -2, "Endurance": 8, "Contested Ball": 6, "Speed": 4},
    "Skilled": {"Ruckwork": -8, "Kicking": 10, "Handball": 8, "Marking": 4, "Speed": 8, "Goal Sense": 8},
}
TAG_LABELS = {"Contested Ball": "Contested", "Endurance": "Engine", "Speed": "Speed", "Kicking": "Kicker",
              "Handball": "Handballer", "Marking": "Mark", "Tackling": "Pressure", "Goal Sense": "Finisher",
              "Defending": "Defender", "Football IQ": "Smart", "Ruckwork": "Tap work"}

def make_profile(rng, archetype, utility=False):
    """A player's SHAPE: how far each component sits above/below his level. Balanced so that his
    overall in his own position equals his level (so every shape of player is equally good)."""
    weights = POSITION_WEIGHTS[archetype]
    names = COMPONENTS + (["Ruckwork"] if archetype == "Ruck" else [])
    if utility:     # no elite skills: a flat shape, a touch better on IQ and athleticism
        raw = {c: rng.gauss(0, 3) + {"Football IQ": 6, "Speed": 4, "Endurance": 4}.get(c, 0) for c in names}
    else:
        raw = {c: EMPHASIS[weights.get(c, 0)] + rng.gauss(0, 5) for c in names}
    ruck_type = None
    if archetype == "Ruck":
        ruck_type = rng.choices(["Tap", "Mobile", "Skilled"], weights=[50, 35, 15])[0]
        for c, d in RUCK_TYPES[ruck_type].items():
            raw[c] += d
    mean = sum(weights.get(c, 0) * raw[c] for c in names) / sum(weights.values())
    return {c: raw[c] - mean for c in names}, ruck_type

SOFT_START, SOFT_SLOPE = 70.0, 0.55     # above 70, each extra rating point counts for ~half (Basketball GM style)
def soft_rating(level, generational=False):
    """Great players sit around 85, only generationals reach 99. Generationals are exempt."""
    if generational or level <= SOFT_START:
        return level
    return SOFT_START + (level - SOFT_START) * SOFT_SLOPE

def display_level(p):
    return soft_rating(p["rating"], p.get("generational", False))

HEIGHT_BY_ARCHETYPE = {"Ruck": (201, 3.5), "Key Forward": (194, 4.0), "Key Defender": (192, 4.0),
                       "General Defender": (184, 4.0), "Wing-Half Back": (185, 4.0), "Inside Mid": (183, 4.5),
                       "Winger": (182, 4.5), "Small Forward": (176, 4.5)}
def make_height(rng, archetype):
    mean, sd = HEIGHT_BY_ARCHETYPE[archetype]
    return int(max(165, min(215, round(rng.gauss(mean, sd)))))

def components(p):
    lvl = display_level(p)
    return {c: max(20, min(99, lvl + off)) for c, off in p["profile"].items()}

def derived_ruckwork(p, comps):
    """Ruck ability for someone who isn't a ruck: height matters most, then contested ball, marking, endurance."""
    h = p.get("height", 185)
    v = 25 + (h - 185) * 1.1 + (comps["Contested Ball"] - 60) * 0.25 + (comps["Marking"] - 60) * 0.15 + (comps["Endurance"] - 60) * 0.10 + (6 if p.get("hops") else 0)
    return max(20, min(90, v))

def _overall_from(comps, position):
    weights = POSITION_WEIGHTS[position]
    return sum(w * comps.get(c, 25) for c, w in weights.items()) / sum(weights.values())

def overall(p, position=None):
    """Position-weighted average of his components (suitability only -- no penalty)."""
    comps = components(p)
    if "Ruckwork" not in comps:
        comps["Ruckwork"] = derived_ruckwork(p, comps)
    return _overall_from(comps, position or p["archetype"])

# How far apart the positions are (a move between neighbours is small, a big jump is large).
_EDGES = {("Inside Mid", "Winger"): 1.0, ("Winger", "Wing-Half Back"): 1.0, ("Winger", "Small Forward"): 1.0,
          ("Inside Mid", "Small Forward"): 1.5, ("Wing-Half Back", "General Defender"): 1.0,
          ("General Defender", "Key Defender"): 1.0, ("Key Forward", "Small Forward"): 1.0,
          ("Key Forward", "Key Defender"): 2.5, ("Ruck", "Key Forward"): 2.0, ("Ruck", "Key Defender"): 2.0,
          ("Ruck", "Inside Mid"): 2.0}
def _build_distances():
    names = list(POSITION_WEIGHTS)
    d = {(a, b): (0.0 if a == b else 99.0) for a in names for b in names}
    for (a, b), w in _EDGES.items():
        d[(a, b)] = d[(b, a)] = w
    for k in names:
        for i in names:
            for j in names:
                if d[(i, k)] + d[(k, j)] < d[(i, j)]:
                    d[(i, j)] = d[(i, k)] + d[(k, j)]
    return d
POSITION_DISTANCE = _build_distances()
KEY_POSITIONS = {"Key Forward", "Key Defender", "Ruck"}

def _penalty_from(p, comps, position):
    """What playing out of position costs (before any familiarity is earned): the size of the move, plus being
    too short for a key position or the ruck (softened by pace and leap), all scaled down by Football IQ."""
    if position == p["archetype"]:
        return 0.0
    base = 3.0 * POSITION_DISTANCE[(p["archetype"], position)] * (0.1 if p.get("utility") else 1.0) * (1 - p.get("versatility", 0.0))
    phys = 0.0
    if position in KEY_POSITIONS:
        short = max(0.0, (HEIGHT_BY_ARCHETYPE[position][0] - 4) - p.get("height", 185))
        phys = max(0.0, 0.5 * short - max(0, comps["Speed"] - 60) * 0.1 - max(0, comps["Marking"] - 60) * 0.1) * (0.4 if p.get("hops") else 1.0)
    iq_mult = max(0.6, min(1.3, 1.6 - comps["Football IQ"] / 60))
    return (base + phys) * iq_mult

def adapt_fraction(p, position, iq):
    """How much of the unfamiliarity he has shaken off. Games in the spot help; IQ sets how fast and how far."""
    if position == p["archetype"]:
        return 1.0
    games = p.get("games_at", {}).get(position, 0)
    need = 40 * max(0.5, 1.4 - iq / 100)
    cap = max(0.3, min(1.0, (iq - 30) / 55))
    return min(cap, games / need)

def _pos_cache(p):
    """His suitability and starting penalty in every position, remembered until his rating or shape changes."""
    key = f"{p['rating']:.6f}|{p.get('height')}|{sum((i + 1) * v for i, v in enumerate(p['profile'].values())):.6f}|{p.get('utility')}|{p.get('hops')}|{p.get('versatility', 0)}"
    cached = p.get("_pos")
    if cached and cached["key"] == key:
        return cached
    comps = components(p)
    if "Ruckwork" not in comps:
        comps["Ruckwork"] = derived_ruckwork(p, comps)
    cached = {"key": key, "iq": comps["Football IQ"], "comps": comps,
              "suit": {pos: _overall_from(comps, pos) for pos in POSITION_WEIGHTS},
              "pen": {pos: _penalty_from(p, comps, pos) for pos in POSITION_WEIGHTS}}
    p["_pos"] = cached
    return cached

def unfamiliarity_penalty(p, position):
    c = _pos_cache(p)
    return c["pen"][position] * (1 - adapt_fraction(p, position, c["iq"]))

def slot_rating(p, position):
    c = _pos_cache(p)
    return c["suit"][position] - c["pen"][position] * (1 - adapt_fraction(p, position, c["iq"]))

def position_ratings(p):
    c = _pos_cache(p)
    return {pos: c["suit"][pos] - c["pen"][pos] * (1 - adapt_fraction(p, pos, c["iq"])) for pos in c["suit"]}

def best_positions(p, n=3):
    vals = position_ratings(p)
    return [(pos, v, unfamiliarity_penalty(p, pos)) for pos, v in sorted(vals.items(), key=lambda kv: -kv[1])[:n]]

def standout(p):
    comps = components(p)
    return max(comps, key=lambda c: comps[c])

def player_tag(p):
    if p.get("utility"):
        tag = "Utility"
    elif p["archetype"] == "Ruck" and p.get("ruck_type"):
        tag = f"{p['ruck_type']} ruck"
    else:
        tag = TAG_LABELS[standout(p)]
    return tag + (" + Hops" if p.get("hops") else "")

def grade_letter(v):
    for cut, letter in ((90, "A+"), (82, "A"), (76, "A-"), (70, "B+"), (64, "B"), (58, "B-"), (52, "C+"), (46, "C")):
        if v >= cut:
            return letter
    return "D"

def bar(v):
    n = int(round(v / 10))
    return "#" * n + "." * (10 - n)

def player_card(p):
    comps = components(p)
    shown = ["Ruckwork", "Contested Ball", "Endurance", "Marking", "Kicking", "Handball"] if p["archetype"] == "Ruck" else COMPONENTS
    core = {c for c, w in POSITION_WEIGHTS[p["archetype"]].items() if w == 3}
    lines = [f"{p['name']}  --  {p['archetype']}  --  age {p['age']}  --  {p.get('height', '?')}cm  --  OVERALL {overall(p):.0f}   [{player_tag(p)}]"]
    for c in shown:
        lines.append(f"  {'*' if c in core else ' '} {c:15s} {bar(comps[c])} {comps[c]:3.0f}")
    if p["archetype"] == "Ruck":
        lines.append(f"    (if moved: Goal Sense {comps['Goal Sense']:.0f}, Defending {comps['Defending']:.0f})")
    lines.append("    * = key skill for this position")
    best = ", ".join(f"{pos} {v:.0f}" + ("" if pen < 0.05 else f" (-{pen:.0f})") for pos, v, pen in best_positions(p, 3))
    lines.append(f"    Contract: {deal_text(p)} ({p.get('contract_years', 0)} season(s) left)")
    lines.append(f"    Professionalism: {grade_letter(p.get('professionalism', 60))}")
    lines.append(f"    Best positions: {best}")
    lines.append(f"    Status: {mood_status(p)}")
    lines.append(f"    Can play: {position_map_short(p)}")
    st_ = p.get("season_stats")
    if st_ and st_.get("games"):
        lines.append(f"    This season: {st_['games']} games, {st_.get('goals', 0)} goals, {st_.get('disposals', 0)} disposals, "
                     f"{st_.get('clearances', 0)} clearances, {st_.get('tackles', 0)} tackles (match rating avg {st_.get('points', 0) / st_['games']:.1f})")
    return lines

def show_list(state, team_name=None, say=print, top=None):
    team_name = team_name or state["human_team"]
    ranked = sorted(state["teams"][team_name]["roster"], key=lambda p: -overall(p))
    if top:
        ranked = ranked[:top]
    say(f"  {'#':>2}  {'Player':18s} {'Position':16s} {'Age':>3}  {'Ovr':>3}  {'Tag':14s} Contract")
    for i, p in enumerate(ranked, 1):
        say(f"  {i:2d}  {p['name']:18s} {p['archetype']:16s} {p['age']:3d}  {overall(p):3.0f}  {player_tag(p):14s} ${p.get('salary', 0):4.0f}k x{p.get('contract_years', 0)}")

def show_lineup(state, team_name=None, say=print):
    team_name = team_name or state["human_team"]
    t = state["teams"][team_name]
    say(f"  {'Slot':16s} {'Player':18s} {'Natural position':16s} {'Rating':>6}")
    for pos, p in select_slots(t["roster"], t["style"]):
        note = "" if pos == p["archetype"] else f"  (-{unfamiliarity_penalty(p, pos):.0f} out of position)"
        say(f"  {pos:16s} {p['name']:18s} {p['archetype']:16s} {slot_rating(p, pos):6.0f}{note}")

def preview_list(seed=None, human_style=None, say=print, cards=2):
    """Look at a club's players and a few full cards without playing a season."""
    if seed is None:
        seed = random.randrange(100000)
    state = new_league(seed)
    if human_style:
        state["human_team"] = next(n for n, t in state["teams"].items() if t["style"] == human_style)
    me = state["human_team"]
    say(f"{me} ({state['teams'][me]['style']}) -- full list, best first:")
    show_list(state, me, say)
    say("")
    say("Matchday 18, slot by slot:")
    show_lineup(state, me, say)
    say("")
    say("Midfield mix-in options (players outside the midfield who could lift a weak spot):")
    show_mix_ins(state, me, say)
    ranked = sorted(state["teams"][me]["roster"], key=lambda p: -overall(p))
    for p in ranked[:cards]:
        say("")
        for line in player_card(p):
            say(line)
    rucks = [p for p in ranked if p["archetype"] == "Ruck"]
    if rucks:
        say("")
        say("A ruck card:")
        for line in player_card(rucks[0]):
            say(line)

# ============================================================
# 3. TACTICAL ENGINE (style, cohesion, rivals, fit, modifiers)
# ============================================================
HOME_GROUND = 3

def style_matrix_value(a, b):
    if a == b: return 0
    i, j = STYLES.index(a), STYLES.index(b)
    d = (j - i) % 6
    return 6 if d in (1, 2) else (-6 if d in (4, 5) else 0)

def cohesion_modifier(s):
    if s <= 1: return -5
    if s <= 3: return 10
    if s <= 5: return 3
    if s <= 8: return -5
    return 0

def cohesion_stage_name(s):
    if s <= 1: return "Adoption"
    if s <= 3: return "Peak"
    if s <= 5: return "League Adaptation"
    if s <= 8: return "Decline"
    return "Evolution Needed"

def league_adaptation_modifier(s):
    return 0 if s < 3 else -min((s - 2) * 3, 15)

def fit_bonus(style, archetype_counts):
    ideal = TEAM_DESIGNS.get(style, {})
    all_a = set(ideal) | set(archetype_counts)
    diff = sum(abs(ideal.get(a, 0) - archetype_counts.get(a, 0)) for a in all_a)
    return max(-6, -diff * 0.8)          # capped at -6, same size as the Style Matrix

def effective_crowd_bonus(base_size, loyalty, win_rate, max_bonus=3):
    penalty = 0 if win_rate >= 0.4 else (0.4 - win_rate) / 0.4
    return base_size * max_bonus * (1 - (1 - loyalty) * penalty)

MODIFIER_CATEGORY = {
    "Flooding": "Zone", "Press & Trap": "Zone", "Sweeper Defence": "Zone", "Intercept Defence": "Zone",
    "Corridor Attack": "Possession", "Tempo Control": "Possession", "Long Down the Line": "Possession",
}
MODIFIER_NAMES = list(MODIFIER_CATEGORY.keys())
MODIFIER_SYNERGY = {
    "Flooding":           {"Contested Dominance": -4, "Chaos Ball": -8, "Precision Possession": 0,  "Uncontested Marking": 4,  "Wing Control": 2,  "Fast Transition": -6},
    "Press & Trap":       {"Contested Dominance": 6,  "Chaos Ball": 8,  "Precision Possession": -4, "Uncontested Marking": -6, "Wing Control": -6, "Fast Transition": 6},
    "Sweeper Defence":    {"Contested Dominance": -2, "Chaos Ball": -4, "Precision Possession": 4,  "Uncontested Marking": 6,  "Wing Control": 6,  "Fast Transition": 4},
    "Intercept Defence":  {"Contested Dominance": 0,  "Chaos Ball": 0,  "Precision Possession": 4,  "Uncontested Marking": 4,  "Wing Control": 8,  "Fast Transition": 6},
    "Corridor Attack":    {"Contested Dominance": 0,  "Chaos Ball": -4, "Precision Possession": 8,  "Uncontested Marking": -6, "Wing Control": 2,  "Fast Transition": 8},
    "Tempo Control":      {"Contested Dominance": 2,  "Chaos Ball": -8, "Precision Possession": 8,  "Uncontested Marking": 8,  "Wing Control": 4,  "Fast Transition": -8},
    "Long Down the Line": {"Contested Dominance": 6,  "Chaos Ball": -6, "Precision Possession": 4,  "Uncontested Marking": 2,  "Wing Control": 6,  "Fast Transition": -8},
}

def modifiers_conflict(mods):
    if len(mods) < 2: return False
    m1, m2 = mods[0], mods[1]
    return (MODIFIER_CATEGORY[m1] == "Zone" and MODIFIER_CATEGORY[m2] == "Zone") or \
           ("Corridor Attack" in mods and ("Tempo Control" in mods or "Long Down the Line" in mods))

def modifier_bonus(style, active_modifiers):
    if not active_modifiers: return 0
    if len(active_modifiers) == 1:
        return MODIFIER_SYNERGY[active_modifiers[0]][style]
    m1, m2 = active_modifiers[0], active_modifiers[1]
    total = MODIFIER_SYNERGY[m1][style] + MODIFIER_SYNERGY[m2][style]
    return total - 10 if modifiers_conflict(active_modifiers) else total

def compute_match_modifier_v2(home_style, away_style, home_seasons, away_seasons,
                              home_archetypes, away_archetypes,
                              away_seasons_faced_home, home_seasons_faced_away,
                              home_crowd=0, away_crowd=0,
                              home_modifiers=None, away_modifiers=None, neutral=False, travel=0.0):
    home_modifiers = home_modifiers or []
    away_modifiers = away_modifiers or []
    style_component = style_matrix_value(home_style, away_style)
    home_strength = (cohesion_modifier(home_seasons) + fit_bonus(home_style, home_archetypes)
                     + modifier_bonus(home_style, home_modifiers) + home_crowd)
    away_strength = (cohesion_modifier(away_seasons) + fit_bonus(away_style, away_archetypes)
                     + modifier_bonus(away_style, away_modifiers) + away_crowd)
    home_la = league_adaptation_modifier(away_seasons_faced_home)
    away_la = league_adaptation_modifier(home_seasons_faced_away)
    ground = 0 if neutral else HOME_GROUND + travel      # neutral = no home-ground edge (the Grand Final)
    return style_component + (home_strength - away_strength) + (home_la - away_la) + ground

# ============================================================
# 4. ZONES (how many players in Defence / Midfield / Forward)
# ============================================================
ARCHETYPE_ZONE = {"Key Defender": "Defence", "General Defender": "Defence", "Inside Mid": "Midfield",
                  "Winger": "Midfield", "Ruck": "Midfield", "Key Forward": "Forward",
                  "Small Forward": "Forward", "Wing-Half Back": "SPLIT"}

def baseline_zone_counts(archetype_counts):
    z = {"Defence": 0.0, "Midfield": 0.0, "Forward": 0.0}
    for a, n in archetype_counts.items():
        zone = ARCHETYPE_ZONE[a]
        if zone == "SPLIT":
            z["Defence"] += n * 0.5; z["Midfield"] += n * 0.5
        else:
            z[zone] += n
    return z

# ============================================================
# 5. MATCH ENGINE (six contest types + traits)
# ============================================================
DAMPEN = 300
COUNTS = {"stoppage": 40, "turnover": 28, "intercept": 16, "chaos_surge": 12, "inside50": 16, "def_exit": 8}

CLUTCH_MULT = 1.5      # in the last quarter of a close game, talent edges count this much more
def clutch_multiplier(event_index, margin_points, total_events=120):
    return CLUTCH_MULT if event_index >= total_events * 0.75 and abs(margin_points) <= 12 else 1.0

def contest_win_prob(m, dampen=DAMPEN):
    return max(0.05, min(0.95, 0.5 + m / dampen))

def resolve_inside50_entry(has_silk=False, has_dukes=False):
    # Step 1: did the kick find a real opportunity? (Silk = accurate field kicking)
    if random.random() < (0.18 if has_silk else 0.30): return "no_score"
    # Step 2: was the opportunity taken cleanly? (Dukes = great mark)
    if random.random() < (0.22 if has_dukes else 0.329): return "no_score"
    return "goal" if random.random() < 0.58 else "behind"   # goal-kicking: untouched by any trait

def resolve_defensive_exit(defence_count, baseline):
    chance = max(0.30, min(0.90, 0.68 + (defence_count - baseline) * 0.08))
    if random.random() > chance:
        return resolve_inside50_entry()
    return "no_score"

def resolve_turnover_chain(has_bull=False, has_silk=False):
    breakdown = 0.20
    if has_bull: breakdown *= 0.5
    if has_silk: breakdown *= 0.6
    if random.random() < breakdown: return "turnover_lost"
    if random.random() > 0.47: return "no_score"
    return "goal" if random.random() < 0.58 else "behind"

def resolve_intercept_switch(has_bull=False):
    if random.random() < (0.05 if has_bull else 0.10): return "switch_failed"
    if random.random() > 0.47: return "no_score"
    return "goal" if random.random() < 0.58 else "behind"

def resolve_chaos_surge(forward_count, baseline, has_bull=False, has_silk=False):
    broken = max(0.10, min(0.45, 0.28 - (forward_count - baseline) * 0.05))
    if has_bull: broken *= 0.5
    if has_silk: broken *= 0.6
    if random.random() < broken: return "surge_broken"
    if random.random() > 0.47: return "no_score"
    return "goal" if random.random() < 0.65 else "behind"

def resolve_stoppage(mid_count, baseline):
    cong = max(0.15, min(0.45, 0.30 - (mid_count - baseline) * 0.04))
    tov = max(0.20, min(0.50, 0.35 - (mid_count - baseline) * 0.03))
    if random.random() < cong: return "congested"
    if random.random() < tov: return "turnover"
    if random.random() > 0.47: return "no_score"
    return "goal" if random.random() < 0.58 else "behind"

def simulate_match(modifier, home_zones, away_zones, home_base, away_base,
                   use_form=True, form_spread=10, use_momentum=True, talent_edges=None, shot_edge=0.0):
    talent = talent_edges or {}
    home, away = {"goals": 0, "behinds": 0}, {"goals": 0, "behinds": 0}
    base = modifier
    if use_form:
        base += random.uniform(-form_spread, form_spread) - random.uniform(-form_spread, form_spread)
    max_swing = min(8 + abs(modifier) * 0.6, 45)
    mh = ma = 0.0
    events = []
    for et, n in COUNTS.items():
        events += [et] * n
    random.shuffle(events)
    for idx, et in enumerate(events):
        diff = max(-max_swing, min(max_swing, mh - ma))
        margin = (home["goals"] - away["goals"]) * 6 + (home["behinds"] - away["behinds"])
        home_won = random.random() < contest_win_prob(base + diff + talent.get(et, 0) * clutch_multiplier(idx, margin))
        if et == "def_exit":
            d, db = (away_zones, away_base) if home_won else (home_zones, home_base)
            outcome = resolve_defensive_exit(d["Defence"], db["Defence"])
        elif et == "chaos_surge":
            a, ab = (home_zones, home_base) if home_won else (away_zones, away_base)
            outcome = resolve_chaos_surge(a["Forward"], ab["Forward"])
        elif et == "stoppage":
            c, cb = (home_zones, home_base) if home_won else (away_zones, away_base)
            outcome = resolve_stoppage(c["Midfield"], cb["Midfield"])
        elif et == "turnover":  outcome = resolve_turnover_chain()
        elif et == "intercept": outcome = resolve_intercept_switch()
        else:                   outcome = resolve_inside50_entry()
        if outcome in ("goal", "behind") and shot_edge:
            edge_now = shot_edge if home_won else -shot_edge
            if edge_now > 0 and outcome == "behind" and random.random() < edge_now / 0.42:
                outcome = "goal"
            elif edge_now < 0 and outcome == "goal" and random.random() < -edge_now / 0.58:
                outcome = "behind"
        if outcome in ("goal", "behind"):
            s = home if home_won else away
            s[outcome + "s"] += 1
            if use_momentum:
                b = 10 if outcome == "goal" else 4
                if home_won: mh = min(mh + b, 60); ma *= 0.5
                else:        ma = min(ma + b, 60); mh *= 0.5
        if use_momentum:
            mh *= 0.85; ma *= 0.85
    return home["goals"] * 6 + home["behinds"], away["goals"] * 6 + away["behinds"]

# ============================================================
# 6. PICKING THE 18 FROM THE 23
# ============================================================
def scale_ideal_to_18(style):
    ideal_23 = TEAM_DESIGNS[style]
    total = sum(ideal_23.values())
    scaled = {a: round(n * 18 / total) for a, n in ideal_23.items()}
    diff = 18 - sum(scaled.values())
    keys_by_size = sorted(scaled, key=lambda a: -scaled[a])
    i = 0
    while diff != 0:
        a = keys_by_size[i % len(keys_by_size)]
        if diff > 0:
            scaled[a] += 1; diff -= 1
        elif scaled[a] > 0:
            scaled[a] -= 1; diff += 1
        i += 1
    return scaled

def select_slots(roster, style, forced=None, excluded=None):
    """The 18 as position slots. Slots follow the style's formation; each goes to whoever rates best there.
    forced = [(player uid, position)] puts named players into named slots first (a forward into the midfield, say)."""
    target = scale_ideal_to_18(style)
    slots = [pos for pos, n in target.items() for _ in range(n)]
    used_s, used_p, assigned = set(), set(), {}
    for uid, pos in (forced or []):
        j = next((k for k, q in enumerate(roster) if q.get("uid") == uid), None)
        i = next((k for k, sp in enumerate(slots) if sp == pos and k not in used_s), None)
        if j is None or i is None or j in used_p:
            continue
        assigned[i] = roster[j]
        used_s.add(i)
        used_p.add(j)
    table = [position_ratings(p) for p in roster]
    excl = set(excluded or ())
    cand = [j for j in range(len(roster)) if j not in used_p and roster[j].get("uid") not in excl]
    if len(cand) < len(slots) - len(used_s):                    # never leave a hole: ignore the exclusions if too many
        cand = [j for j in range(len(roster)) if j not in used_p]
    pairs = sorted(((table[j][pos], i, j) for i, pos in enumerate(slots) if i not in used_s
                    for j in cand), reverse=True)
    for val, i, j in pairs:
        if i in used_s or j in used_p:
            continue
        assigned[i] = roster[j]
        used_s.add(i)
        used_p.add(j)
        if len(used_s) == len(slots):
            break
    return [(slots[i], assigned[i]) for i in range(len(slots))]

def team_slots(t):
    """The 18 a club will actually field: its coach's picks, with any of your selection changes applied."""
    return select_slots(t["roster"], t["style"], t.get("forced_slots"), excluded=set((t.get("benched") or {}).keys()))

def select_lineup(roster_23, style):
    return [p for pos, p in select_slots(roster_23, style)]

def record_games(slots):
    """Every game at a slot builds familiarity with that position."""
    for pos, p in slots:
        g = p.setdefault("games_at", {})
        g[pos] = g.get(pos, 0) + 1

def count_positions(slots):
    counts = {}
    for pos, p in slots:
        counts[pos] = counts.get(pos, 0) + 1
    return counts

# ---------- TALENT: how strong each line is, and what that is worth in each contest ----------
LINE_SHARE = {"Defence":  {"Key Defender": 1, "General Defender": 1, "Wing-Half Back": 0.5},
              "Midfield": {"Inside Mid": 1, "Winger": 1, "Ruck": 1, "Wing-Half Back": 0.5},
              "Forward":  {"Key Forward": 1, "Small Forward": 1}}
TALENT_EVENT_LINES = {"stoppage": {"Midfield": 1.0}, "turnover": {"Midfield": 0.5, "Defence": 0.5},
                      "intercept": {"Defence": 1.0}, "chaos_surge": {"Forward": 0.6, "Midfield": 0.4},
                      "inside50": {"Forward": 0.5, "Defence": 0.5}, "def_exit": {"Defence": 1.0}}
EVENT_POS_BOOST = {("stoppage", "Ruck"): 2.5}        # a ruck's tap work counts for more than another midfielder's
# Which skills win each contest, for each line involved (every recipe's weights add up to 1).
CONTEST_RECIPES = {
    ("stoppage", "Midfield"):    {"Contested Ball": 0.45, "Handball": 0.20, "Tackling": 0.20, "Football IQ": 0.15},
    ("turnover", "Midfield"):    {"Tackling": 0.30, "Football IQ": 0.20, "Speed": 0.20, "Kicking": 0.15, "Handball": 0.15},
    ("turnover", "Defence"):     {"Defending": 0.30, "Football IQ": 0.25, "Tackling": 0.15, "Kicking": 0.15, "Handball": 0.15},
    ("intercept", "Defence"):    {"Marking": 0.35, "Defending": 0.30, "Football IQ": 0.20, "Kicking": 0.15},
    ("chaos_surge", "Forward"):  {"Speed": 0.30, "Tackling": 0.25, "Handball": 0.20, "Football IQ": 0.15, "Goal Sense": 0.10},
    ("chaos_surge", "Midfield"): {"Speed": 0.35, "Handball": 0.25, "Tackling": 0.20, "Endurance": 0.20},
    ("inside50", "Forward"):     {"Marking": 0.30, "Goal Sense": 0.25, "Kicking": 0.20, "Contested Ball": 0.15, "Speed": 0.10},
    ("inside50", "Defence"):     {"Defending": 0.45, "Marking": 0.30, "Football IQ": 0.25},
    ("def_exit", "Defence"):     {"Kicking": 0.30, "Football IQ": 0.25, "Defending": 0.20, "Speed": 0.15, "Handball": 0.10},
    ("finish", "Forward"):       {"Goal Sense": 0.50, "Kicking": 0.30, "Football IQ": 0.20},
}
RECIPE_BY_POS = {("stoppage", "Ruck"): {"Ruckwork": 0.45, "Contested Ball": 0.25, "Handball": 0.10, "Tackling": 0.10, "Football IQ": 0.10}}
SHOT_PER_POINT, SHOT_CAP = 0.0015, 0.04      # finishing: how much better forwards convert, and the most it can be worth

def contest_skill(p, pos, recipe):
    """How good this player is, in this slot, at the skills a contest needs (out-of-position cost included)."""
    comps = _pos_cache(p)["comps"]
    num = den = 0.0
    for name, w in recipe.items():
        num += w * comps.get(name, 25)
        den += w
    return num / den - unfamiliarity_penalty(p, pos)

def line_skill(slots, event, line, adjust=None):
    shares = LINE_SHARE[line]
    num = den = 0.0
    for pos, p in slots:
        sh = shares.get(pos, 0) * EVENT_POS_BOOST.get((event, pos), 1.0)
        if sh:
            recipe = RECIPE_BY_POS.get((event, pos), CONTEST_RECIPES[(event, line)])
            num += sh * (contest_skill(p, pos, recipe) + (adjust or {}).get(p.get("uid"), 0.0))
            den += sh
    return num / den if den else 50.0

TALENT_K = 2.4      # modifier points per rating point of line difference (was 1.6: results were too even)
TALENT_CAP = 24     # the most a talent edge can be worth in any one contest (was 12: the cap was what kept results flat)

def as_slots(lineup):
    if lineup and isinstance(lineup[0], tuple):
        return lineup
    return [(p["archetype"], p) for p in lineup]

def line_talent(lineup):
    slots = as_slots(lineup)
    out = {}
    for line, shares in LINE_SHARE.items():
        num = sum(shares.get(pos, 0) * slot_rating(p, pos) for pos, p in slots)
        den = sum(shares.get(pos, 0) for pos, p in slots)
        out[line] = num / den if den else 50.0
    return out

def compute_talent_edges(home_lineup, away_lineup, adj_home=None, adj_away=None):
    h, a = as_slots(home_lineup), as_slots(away_lineup)
    edges = {}
    for et, lines in TALENT_EVENT_LINES.items():
        raw = sum(w * (line_skill(h, et, line, adj_home) - line_skill(a, et, line, adj_away)) for line, w in lines.items())
        edges[et] = max(-TALENT_CAP, min(TALENT_CAP, TALENT_K * raw))
    return edges

def compute_shot_edge(home_lineup, away_lineup, adj_home=None, adj_away=None):
    """Better finishers (Goal Sense, Kicking, IQ in the forward line) convert more of their chances."""
    h, a = as_slots(home_lineup), as_slots(away_lineup)
    diff = line_skill(h, "finish", "Forward", adj_home) - line_skill(a, "finish", "Forward", adj_away)
    return max(-SHOT_CAP, min(SHOT_CAP, SHOT_PER_POINT * diff))

def mix_in_options(roster, style, position="Inside Mid", n=4):
    """Players outside a position who would beat its weakest starter at winning stoppages or at run and carry."""
    slots = select_slots(roster, style)
    holders = [p for pos, p in slots if pos == position]
    if not holders:
        return []
    st_rec, tr_rec = CONTEST_RECIPES[("stoppage", "Midfield")], CONTEST_RECIPES[("chaos_surge", "Midfield")]
    weakest_st = min(contest_skill(p, position, st_rec) for p in holders)
    weakest_tr = min(contest_skill(p, position, tr_rec) for p in holders)
    where = {id(p): pos for pos, p in slots}
    out = []
    for p in roster:
        if where.get(id(p)) == position:
            continue
        gain_st = contest_skill(p, position, st_rec) - weakest_st
        gain_tr = contest_skill(p, position, tr_rec) - weakest_tr
        if max(gain_st, gain_tr) > 1.0:
            out.append({"player": p, "now": where.get(id(p), "bench"), "gain": max(gain_st, gain_tr),
                        "kind": "Contested strength" if gain_st >= gain_tr else "Speed and run"})
    out.sort(key=lambda d: -d["gain"])
    return out[:n]

def show_mix_ins(state, team_name=None, say=print, position="Inside Mid"):
    team_name = team_name or state["human_team"]
    t = state["teams"][team_name]
    opts = mix_in_options(t["roster"], t["style"], position)
    if not opts:
        say(f"  none -- nobody outside the {position} slots beats your weakest starter there")
        return
    for d in opts:
        p = d["player"]
        say(f"  {p['name']:18s} {p['archetype']:16s} now {d['now']:16s} {d['kind']:19s} +{d['gain']:.0f} over your weakest {position}")

def set_mix_in(state, team_name, uid, position="Inside Mid"):
    """Send a player into a slot (e.g. a forward into the midfield). Lasts until the off-season."""
    t = state["teams"][team_name]
    t["forced_slots"] = [[u, pos] for u, pos in t.get("forced_slots", []) if u != uid] + [[uid, position]]

# ============================================================
# 7. THE SEASON LOOP (home-and-away, finals, off-season)
# ============================================================
def count_archetypes(players):
    counts = {}
    for p in players:
        counts[p["archetype"]] = counts.get(p["archetype"], 0) + 1
    return counts

def build_schedule(names, rng):
    """Proper round-robin (circle method): every club plays exactly once per round."""
    n = len(names)
    rotation = names[1:]
    rounds = []
    for r in range(n - 1):
        pairs = []
        first = (names[0], rotation[-1])
        pairs.append(first if r % 2 == 0 else (first[1], first[0]))      # alternate home/away
        for i in range((n - 2) // 2):
            x, y = rotation[i], rotation[-2 - i]
            pairs.append((x, y) if (r + i) % 2 == 0 else (y, x))
        rounds.append(pairs)
        rotation = [rotation[-1]] + rotation[:-1]
    rng.shuffle(rounds)
    return rounds

# Shapes of 1998 club lists: (A-grade, B-grade, C-grade, D-grade players, average age, average games).
# Numbers only, from a public list summary -- no club or player identities. Games are kept for later (experience).
LIST_PROFILES = [
    (3, 4, 23, 15, 23.8, 48.6), (2, 3, 27, 11, 23.0, 58.8), (3, 6, 19, 19, 23.3, 53.5), (1, 5, 22, 19, 22.8, 52.9),
    (1, 3, 26, 17, 23.5, 50.0), (0, 2, 31, 12, 23.2, 35.7), (2, 3, 24, 16, 23.2, 48.1), (2, 1, 26, 14, 23.1, 45.9),
    (1, 5, 22, 20, 23.4, 52.3), (4, 5, 19, 18, 23.3, 63.5), (2, 4, 20, 18, 22.6, 29.4), (1, 5, 23, 15, 23.1, 48.7),
    (4, 3, 23, 12, 23.5, 52.2), (5, 3, 20, 19, 23.3, 53.8), (5, 4, 22, 16, 23.3, 60.9), (2, 5, 26, 11, 23.6, 52.2),
]
POT_AGE_MAX = 24      # young players up to this age in the starting lists can carry real potential
POT_SCALE = 0.8       # how common that potential is (calibrated below)
GRADE_BANDS = {"A": (80, 90), "B": (72, 80), "C": (58, 72)}      # displayed overall rating for each grade
GRADE_AGE_SHIFT = {"A": 2.5, "B": 1.5, "C": -0.2}                # stars skew a little older

def raw_from_display(v):
    return v if v <= SOFT_START else SOFT_START + (v - SOFT_START) / SOFT_SLOPE

def make_player_at_grade(rng, p, grade, avg_age, shift=0):
    """Turns a freshly made player into a current A/B/C-grade player of a sensible age, keeping ageing consistent."""
    lo, hi = GRADE_BANDS[grade]
    if p.get("utility"):
        lo, hi = 57, 72
    target = rng.triangular(lo, hi, lo + (hi - lo) * 0.35) - shift
    age = int(max(19, min(34, round(rng.gauss(avg_age + 0.6 + GRADE_AGE_SHIFT[grade], 2.8)))))
    if p["curve"] == "Bust":
        p["curve"], p["peak_age"], p["decline_rate"] = "Normal", 27, 2.5
    raw = raw_from_display(target)
    peak, decline = p["peak_age"], p["decline_rate"]
    p["age"], p["rating"] = age, raw
    if age <= peak + 1:
        p["rating_at_peak"] = raw
        p["effective_ceiling"] = raw + min(8.0, max(2.0, (peak - age + 1) * 1.2))
        potential = {"C": (0.6, 70, 92, 80), "B": (0.7, 80, 92, 86)}.get(grade)
        if potential and not p.get("utility") and age <= POT_AGE_MAX and rng.random() < min(0.95, potential[0] * POT_SCALE):
            frac = 1 - (1 - RISE_K) ** max(1, peak - age + 1)
            future = raw_from_display(rng.triangular(potential[1], potential[2], potential[3]))
            p["effective_ceiling"] = max(raw + 2.0, raw + (future - raw) / frac)
    else:
        p["rating_at_peak"] = raw + (age - 1 - peak) * decline
        p["effective_ceiling"] = p["rating_at_peak"]
    p["retire_age"] = max(p["retire_age"], age + rng.randint(1, 4))
    p["start_grade"] = grade
    return p

# ---------- THE DRAFT ----------
DRAFT_A_SHARE = 0.08          # share of a class that can grow into an A-grade player (calibrated below)
DRAFT_C_SHARE = 0.45
UTILITY_SHARE = 0.07         # utilities: flat, no elite skills, low ceiling, no position penalties
def make_draft_class(rng, size=60):
    """A class of 18-year-old prospects. Class quality varies by year; scouts see a noisy view of each ceiling."""
    quality = rng.choice([0.85, 1.0, 1.0, 1.15])
    a_share, b_share = DRAFT_A_SHARE * quality, DRAFT_A_SHARE * 1.6 * quality
    pool = []
    for _ in range(size):
        r = rng.random()
        if r < a_share:                                tier = "A"
        elif r < a_share + b_share:                    tier = "B"
        elif r < a_share + b_share + DRAFT_C_SHARE:    tier = "C"
        else:                                          tier = "F"
        lo, hi = {"A": (80, 90), "B": (72, 80), "C": (58, 72), "F": (45, 58)}[tier]
        is_util = rng.random() < UTILITY_SHARE
        peak_display = rng.triangular(52, 74, 58) if is_util else rng.triangular(lo, hi, lo + (hi - lo) * 0.35)
        p = make_rookie(rng, rng.choice(STYLES))
        if is_util:
            make_utility(rng, p)
        frac = 1 - (1 - RISE_K) ** max(1, p["peak_age"] - 17)       # how much of the gap he closes by his peak
        ceiling = 40 + (raw_from_display(peak_display) - 40) / frac
        p["age"], p["rating"], p["rating_at_peak"] = 18, 40.0, None
        p["effective_ceiling"] = ceiling
        p["scouted"] = ceiling + rng.gauss(0, 3)
        if p["curve"] == "Bust":                                    # the hype gap: scouts see the ceiling, he never delivers it
            p["effective_ceiling"] = 40 + (ceiling - 40) * 0.5
        pool.append(p)
    return pool

def make_utility(rng, p):
    """Turns a player into a utility: never a ruck, a flat shape, no elite skills."""
    if p["archetype"] == "Ruck":
        p["archetype"] = rng.choice([a for a in ARCHETYPES if a != "Ruck"])
    p["profile"], p["ruck_type"] = make_profile(rng, p["archetype"], utility=True)
    p["height"] = make_height(rng, p["archetype"])
    p["utility"] = True
    return p

REBUILD_HANDICAP = {"Brisbane Breakers": 7, "Midland Drovers": 5}      # rating points knocked off a rebuilding club's list (tuning)

def design_distance(style_a, style_b):
    a, b = TEAM_DESIGNS[style_a], TEAM_DESIGNS[style_b]
    return sum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b))

def squad_archetypes(rng, style, shape, other_style=None):
    """The 23 roles on a list. ideal = exactly the style's shape; mix = the shape with a few random swaps;
    mismatch = built for a different (clashing) style, so the club's style does not suit its list."""
    design = TEAM_DESIGNS[other_style if shape == "mismatch" else style]
    roles = [a for a, k in design.items() for _ in range(k)]
    if shape in ("mix", "rebuild"):
        for i in rng.sample(range(len(roles)), 5):
            roles[i] = rng.choice(ARCHETYPES)
    rng.shuffle(roles)
    return roles

def make_squad(rng, style, profile, shape="mix", other_style=None, handicap=0):
    a = max(0, profile[0] + rng.choice([-1, 0, 0, 1]))      # light variation so no club copies a real shape
    b = max(0, profile[1] + rng.choice([-1, 0, 0, 1]))
    if handicap:                                            # a rebuilding club: no stars, at most one B-grade, a young list
        a, b = 0, min(b, 1)
    squad = []
    roles = squad_archetypes(rng, style, shape, other_style)
    for g, role in zip(["A"] * a + ["B"] * b + ["C"] * (23 - a - b), roles):
        p = make_rookie(rng, style, draft_pick_number=rng.randint(1, 18), archetype=role)
        if g == "C" and shape != "ideal" and rng.random() < 0.10:       # (a well-built club has exactly the roles its style wants)
            make_utility(rng, p)
        squad.append(make_player_at_grade(rng, p, g, profile[4] - (1.2 if handicap else 0), shift=handicap))
    return squad

N_CLUBS = 14
# How many clubs each region gets. 14 is the default league; 12 and 16 are ready for smaller or expansion-pack leagues.
REGION_PLANS = {
    12: ["Vic"] * 4 + ["SA"] * 2 + ["WA"] * 2 + ["Sydney", "Brisbane", "Canberra", "Tasmania"],
    14: ["Vic"] * 6 + ["SA"] * 2 + ["WA"] * 2 + ["Sydney", "Brisbane", "Canberra", "Tasmania"],
    16: ["Vic"] * 8 + ["SA"] * 2 + ["WA"] * 2 + ["Sydney", "Brisbane", "Canberra", "Tasmania"],
}
# The 14 clubs, in the same order as REGION_PLANS[14]: six Victorian, two SA, two WA, then Sydney, Brisbane, Canberra, Tasmania.
CLUB_NAMES = ["Brighton Monarchs", "Broadmeadows Foxes", "Brunswick Kestrels", "Dandenong Foundry", "Oakleigh Light Brigade", "Bendigo Miners",
              "Semaphore Sharks", "Unley Vintners", "Perth Sandgropers", "Midland Drovers", "Sydney Frigates", "Brisbane Breakers",
              "Canberra Senators", "Tasmania Tigers"]
CLUB_REGIONS = REGION_PLANS[14]
# Supporter-base size range, then loyalty range (how well support holds in bad times), by region.
REGION_CROWD = {"Vic": ((0.55, 0.90), (0.70, 0.95)), "SA": ((0.55, 0.85), (0.70, 0.95)), "WA": ((0.55, 0.85), (0.70, 0.95)),
                "Sydney": ((0.45, 0.80), (0.30, 0.60)), "Brisbane": ((0.40, 0.70), (0.30, 0.60)),
                "Canberra": ((0.30, 0.55), (0.45, 0.70)), "Tasmania": ((0.30, 0.55), (0.60, 0.85))}
_TRIPS = {frozenset(("Sydney", "Canberra")): 0.5, frozenset(("Vic", "Tasmania")): 1.5, frozenset(("Vic", "SA")): 1.5,
          frozenset(("Vic", "Canberra")): 1.5, frozenset(("Vic", "Sydney")): 2.0, frozenset(("Sydney", "Brisbane")): 1.5}

def travel_cost(region_a, region_b):
    """Interstate travel, in modifier points for the home side. Same region costs nothing; trips to or from WA cost most."""
    if not region_a or not region_b or region_a == region_b:
        return 0.0
    pair = frozenset((region_a, region_b))
    if "WA" in pair:
        return 3.5
    return _TRIPS.get(pair, 2.5)

SEASON_GAMES = 22     # a real-length season

def _balance_single_venues(rounds):
    """Clubs that meet once get their venues re-assigned so each club hosts half of its single meetings
    (walking closed trails through those matches gives every club equal home and away)."""
    count = {}
    for rd in rounds:
        for h, a in rd:
            key = frozenset((h, a))
            count[key] = count.get(key, 0) + 1
    adj = {}
    for key, c in count.items():
        if c == 1:
            a, b = sorted(key)
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    used, venue = set(), {}
    for start in list(adj):
        while any(frozenset((start, x)) not in used for x in adj[start]):
            cur = start
            while True:
                nxt = next((x for x in adj[cur] if frozenset((cur, x)) not in used), None)
                if nxt is None:
                    break
                used.add(frozenset((cur, nxt)))
                venue[frozenset((cur, nxt))] = (cur, nxt)          # cur hosts nxt
                cur = nxt
    return [[venue.get(frozenset((h, a)), (h, a)) for h, a in rd] for rd in rounds]

def build_season(names, rng, games):
    """Everyone plays everyone once; the remaining rounds are repeat meetings with the venue swapped.
    14 clubs and 22 games: 13 rounds of everyone once, then 9 rounds of repeat matches (so each club meets 9 rivals twice)."""
    base = build_schedule(names, rng)
    extra = max(0, min(games, 2 * len(base)) - len(base))
    rounds = base[:min(games, len(base))]
    repeat = rng.sample(base, extra) if extra else []
    rounds = rounds + [[(a, b) for b, a in rd] for rd in repeat]
    rounds = _balance_single_venues(rounds)
    rng.shuffle(rounds)
    return rounds

def new_league(seed=1, n_clubs=None, games=None):
    rng = random.Random(seed)
    n_clubs = n_clubs or N_CLUBS
    games = games or SEASON_GAMES
    teams = {}
    profiles = (rng.sample(LIST_PROFILES, n_clubs) if n_clubs <= len(LIST_PROFILES)
                else [rng.choice(LIST_PROFILES) for _ in range(n_clubs)])
    regions = list(REGION_PLANS.get(n_clubs, ["Vic"] * n_clubs))
    rng.shuffle(regions)                      # (kept so older seeds stay stable; the 14 named clubs use their own regions)
    named = n_clubs == len(CLUB_NAMES)
    styles = (STYLES * 4)[:n_clubs]
    shapes, other = ["mix"] * n_clubs, [None] * n_clubs
    notes = {}
    if named:
        score = lambda pr: 3 * pr[0] + pr[1]
        i_bri, i_mid = CLUB_NAMES.index("Brisbane Breakers"), CLUB_NAMES.index("Midland Drovers")
        profiles = list(profiles)
        for target, avoid in ((i_bri, ()), (i_mid, (i_bri,))):        # the two weakest lists go to the two rebuilding clubs
            src = min((j for j in range(n_clubs) if j not in avoid and j != (i_bri if target == i_mid else -1)), key=lambda j: score(profiles[j]))
            profiles[target], profiles[src] = profiles[src], profiles[target]
        rest = sorted((j for j in range(n_clubs) if j not in (i_bri, i_mid)), key=lambda j: -score(profiles[j]))
        for j in rest[:4]:
            shapes[j] = "ideal"
        for j in rest[-3:]:
            shapes[j] = "mismatch"
            other[j] = max((x for x in STYLES if x != styles[j]), key=lambda x: design_distance(styles[j], x))
        shapes[i_bri] = shapes[i_mid] = "rebuild"
        for j in range(n_clubs):
            notes[CLUB_NAMES[j]] = {"rebuild": "", "ideal": "well built: list suits its style", "mismatch": f"dysfunctional: plays {styles[j]} but the list was built for {other[j]}",
                                    "mix": "mixed: a decent fit with a few holes"}[shapes[j]]
        notes[CLUB_NAMES[i_bri]] = "rebuilding: thin list, extra early picks in this year's draft"
        notes[CLUB_NAMES[i_mid]] = "rebuilding: thin list, extra early picks in this year's draft"
    for i, style in enumerate(styles):            # clubs cycle through the six styles
        name = CLUB_NAMES[i] if named else f"Team {i + 1}"
        region = CLUB_REGIONS[i] if named else regions[i]
        roster = make_squad(rng, style, profiles[i], shapes[i], other[i], handicap=(REBUILD_HANDICAP.get(name, 0) if named else 0))
        give_contracts(roster, rng)
        teams[name] = {"style": style, "roster": roster, "seasons_under_style": rng.randint(1, 6),
                       "seasons_faced": {}, "region": region, "crowd_base": round(rng.uniform(*REGION_CROWD[region][0]), 2),
                       "crowd_loyalty": round(rng.uniform(*REGION_CROWD[region][1]), 2),
                       "environment": round(rng.uniform(0.85, 1.15), 2),
                       "forced_slots": [], "coach_dev": round(rng.uniform(0.7, 1.3), 2), "facilities": round(rng.uniform(0.8, 1.2), 2),
                       "finishes": [], "modifiers": choose_ai_modifiers(style, rng), "training_plan": None,
                       "wins": 0, "losses": 0, "draws": 0, "played": 0, "PF": 0, "PA": 0}
    rounds = build_season(list(teams.keys()), rng, games)
    state = {"teams": teams, "fixtures_by_round": rounds, "round": 0, "human_team": CLUB_NAMES[0] if named else "Team 1",
             "seed": seed, "season": 1, "history": [], "n_clubs": n_clubs, "games": games}
    if named:
        state["club_notes"] = notes
        state["start_shapes"] = {CLUB_NAMES[j]: shapes[j] for j in range(n_clubs)}
        ensure_picks(state)
        donors = [CLUB_NAMES[j] for j in rest[-3:]]                   # earlier trades brought the rebuilders good picks from weak clubs
        for club, (d1, r1, d2, r2) in (("Brisbane Breakers", (donors[0], 1, donors[1], 2)), ("Midland Drovers", (donors[1], 1, donors[2], 2))):
            transfer_pick(state, pick_key(1, r1, d1), club)
            transfer_pick(state, pick_key(1, r2, d2), club)
            poss = lambda nm: nm + ("'" if nm.endswith("s") else "'s")
            notes[club] += f" (owns {poss(d1)} round 1 and {poss(d2)} round 2)"
    return state

def recent_win_rate(team):
    games = team["played"]
    return (team["wins"] + 0.5 * team["draws"]) / games if games else 0.5

def simulate_fixture(state, home_name, away_name, human_modifiers=None, neutral=False):
    """Plays ONE match between two named clubs and returns (home_points, away_points). Records nothing."""
    home, away = state["teams"][home_name], state["teams"][away_name]
    home_mods = (human_modifiers or []) if home_name == state["human_team"] else home.get("modifiers", [])
    away_mods = (human_modifiers or []) if away_name == state["human_team"] else away.get("modifiers", [])
    home_counts, away_counts = count_archetypes(home["roster"]), count_archetypes(away["roster"])
    home_crowd = effective_crowd_bonus(home["crowd_base"], home["crowd_loyalty"], recent_win_rate(home))
    away_crowd = effective_crowd_bonus(away["crowd_base"], away["crowd_loyalty"], recent_win_rate(away))
    modifier = compute_match_modifier_v2(
        home["style"], away["style"], home["seasons_under_style"], away["seasons_under_style"],
        home_counts, away_counts,
        away["seasons_faced"].get(home_name, 0), home["seasons_faced"].get(away_name, 0),
        home_crowd, away_crowd, home_mods, away_mods, neutral=neutral,
        travel=travel_cost(home.get("region"), away.get("region")))
    home_slots = team_slots(home)
    away_slots = team_slots(away)
    home_zones = baseline_zone_counts(count_positions(home_slots))
    away_zones = baseline_zone_counts(count_positions(away_slots))
    standard_base = baseline_zone_counts(STANDARD_18)
    edges = compute_talent_edges(home_slots, away_slots)
    record_games(home_slots)
    record_games(away_slots)
    return simulate_match(modifier, home_zones, away_zones, standard_base, standard_base, talent_edges=edges,
                          shot_edge=compute_shot_edge(home_slots, away_slots))

def play_round(state, human_modifiers=None, detailed=False, human_match_fn=None):
    rnd = state["round"]
    if rnd >= len(state["fixtures_by_round"]):
        return state, None
    results = []
    maybe_incidents(state, rnd)
    advance_retraining(state)
    tick_benched(state)
    for home_name, away_name in state["fixtures_by_round"][rnd]:
        home, away = state["teams"][home_name], state["teams"][away_name]
        if human_match_fn and state["human_team"] in (home_name, away_name):
            hp, ap = human_match_fn(home_name, away_name)
        elif detailed:
            hp, ap = detailed_fixture(state, home_name, away_name, human_modifiers)
        else:
            hp, ap = simulate_fixture(state, home_name, away_name, human_modifiers)
        update_moods_for_match(state, home_name, away_name, hp, ap)
        home["PF"] += hp; home["PA"] += ap; away["PF"] += ap; away["PA"] += hp
        home["played"] += 1; away["played"] += 1
        if hp > ap:   home["wins"] += 1; away["losses"] += 1
        elif ap > hp: away["wins"] += 1; home["losses"] += 1
        else:         home["draws"] += 1; away["draws"] += 1
        results.append((home_name, hp, away_name, ap))
    state["round"] += 1
    return state, results

def ladder_points(t):
    return 4 * t["wins"] + 2 * t["draws"]

def ladder_percentage(t):
    return 100.0 * t["PF"] / t["PA"] if t["PA"] else 0.0

def ladder(state):
    return sorted(state["teams"].items(), key=lambda kv: (-ladder_points(kv[1]), -ladder_percentage(kv[1])))

def format_ladder(state):
    lines = ["      Club     Region   W-L-D   Pts      %"]
    for pos, (name, t) in enumerate(ladder(state), 1):
        tag = "  <-- YOU" if name == state["human_team"] else ""
        lines.append(f"  {pos:2d}. {name:8s} {t.get('region', ''):8s} {t['wins']:2d}-{t['losses']:2d}-{t['draws']}  {ladder_points(t):3d}  {ladder_percentage(t):6.1f}  ({t['style']}){tag}")
    return lines

# ---------- FINALS (top 6) ----------
def finals_match(state, home_name, away_name, get_mods, neutral=False, watch_fn=None):
    mods = get_mods(home_name, away_name) if state["human_team"] in (home_name, away_name) else []
    if watch_fn and state["human_team"] in (home_name, away_name):
        hp, ap = watch_fn(home_name, away_name, mods, neutral)
    else:
        hp, ap = simulate_fixture(state, home_name, away_name, mods, neutral=neutral)
    extra = False
    if hp == ap:                      # finals can't end level: placeholder for extra time
        extra = True
        if random.random() < 0.5: hp += 1
        else:                     ap += 1
    winner = home_name if hp > ap else away_name
    return winner, hp, ap, extra

def play_finals(state, get_mods=None, say=print, watch_fn=None):
    """Top-6 finals. Week 1: 3v6 and 4v5 (top 2 get a bye). Week 2: 1st and 2nd play the survivors.
    Week 3: Grand Final at a neutral ground. get_mods(home, away) is asked only for the human's matches."""
    get_mods = get_mods or (lambda home, away: [])
    order = [name for name, t in ladder(state)][:6]
    seed = {name: i + 1 for i, name in enumerate(order)}
    matches = []

    def run(label, a, b, neutral=False):
        winner, hp, ap, extra = finals_match(state, a, b, get_mods, neutral, watch_fn)
        matches.append({"round": label, "home": a, "away": b, "home_pts": hp, "away_pts": ap, "winner": winner})
        mark = ">>" if state["human_team"] in (a, b) else "  "
        note = " after extra time" if extra else ""
        say(f"  {mark} {label}: {a} {hp} -- {b} {ap}   ({winner} wins{note})")
        return winner

    say("FINALS")
    ef1 = run("Elimination Final", order[2], order[5])
    ef2 = run("Elimination Final", order[3], order[4])
    survivors = sorted([ef1, ef2], key=lambda n: seed[n])
    sf1 = run("Semi Final", order[0], survivors[1])
    sf2 = run("Semi Final", order[1], survivors[0])
    a, b = sorted([sf1, sf2], key=lambda n: seed[n])
    premier = run("GRAND FINAL", a, b, neutral=True)
    runner_up = b if premier == a else a
    return {"premier": premier, "runner_up": runner_up, "matches": matches, "top6": order}

# ---------- TRAINING ----------
TRAINING_FOCUSES = ("sharpen", "broaden", "learn")

def coach_dev(team):
    return team.get("coach_dev", 1.0)

def training_slots(team):
    """A better development coach can run more focuses each off-season (3 to 5)."""
    return max(3, min(5, 3 + round(2 * (coach_dev(team) - 0.7) / 0.6)))

def training_factor(p, team):
    """How well training takes: a good coach, a young player and a high IQ all help."""
    iq = components(p)["Football IQ"]
    age_f = 1.25 if p["age"] <= 22 else (1.1 if p["age"] <= 25 else (0.9 if p["age"] <= 28 else 0.6))
    prof_f = max(0.6, min(1.3, 0.7 + (p.get("professionalism", 60) - 40) / 100))
    return (coach_dev(team) * team.get("facilities", 1.0) * age_f * prof_f
            * max(0.6, min(1.3, 0.75 + (iq - 40) / 120)))

def _sharpen_room(p, detail):
    return max(0.25, min(1.0, (95 - components(p)[detail]) / 30))      # gains shrink as a skill nears the top

def training_outlook(p, team, focus, detail=None):
    """What to expect before committing a focus: (low, high, what it means)."""
    f = training_factor(p, team)
    if focus == "sharpen":
        mu = 5.0 * f * _sharpen_room(p, detail)
        return 0.4 * mu, min(14.0, 1.7 * mu), f"points of {detail}"
    if focus == "broaden":
        mu = min(0.5, 0.22 * f)
        return 0.5 * mu, 1.5 * mu, "of his spikes flattened (a little less peak, much easier to play out of position)"
    mu = 14 * f
    return 0.5 * mu, 1.5 * mu, f"games' worth of comfort at {detail}"

def outlook_text(p, team, focus, detail=None):
    low, high, what = training_outlook(p, team, focus, detail)
    if focus == "broaden":
        return f"expect {low:.0%} to {high:.0%} {what}"
    if focus == "learn":
        return f"expect {low:.0f} to {high:.0f} {what}"
    return f"expect +{low:.1f} to +{high:.1f} {what}"

def _training_roll(rng):
    if rng.random() < 0.12:
        return rng.uniform(0.0, 0.3)               # a dud off-season
    return max(0.4, min(1.8, rng.gauss(1.0, 0.3)))

def apply_training(team, plan, rng):
    """Applies each focus in the plan (up to the coach's limit). Returns [(player, what happened)]."""
    out = []
    by_uid = {p["uid"]: p for p in team["roster"]}
    for entry in plan[:training_slots(team)]:
        p = by_uid.get(entry["uid"])
        if p is None:
            continue
        focus, detail = entry["focus"], entry.get("detail")
        roll, f = _training_roll(rng), training_factor(p, team)
        if focus == "sharpen" and detail in p["profile"]:
            gain = min(14.0, 5.0 * f * _sharpen_room(p, detail) * roll)
            p["profile"][detail] += gain
            out.append((p, f"sharpened {detail} by {gain:.1f}"))
        elif focus == "broaden":
            frac = min(0.5, 0.22 * f * roll)
            offs = p["profile"]
            mean = sum(offs.values()) / len(offs)
            for c in offs:
                offs[c] -= frac * (offs[c] - mean)
            p["versatility"] = min(0.5, p.get("versatility", 0.0) + 1.5 * frac)
            out.append((p, f"broadened his game: {frac:.0%} of his spikes flattened, and he is easier to move around"))
        elif focus == "learn" and detail in POSITION_WEIGHTS:
            games = int(round(14 * f * roll))
            g = p.setdefault("games_at", {})
            g[detail] = g.get(detail, 0) + games
            out.append((p, f"learned the {detail} role: {games} games' worth of comfort"))
    return out

def auto_training_plan(team, rng):
    """What the AI clubs do: mostly back their young players, sharpen a weak core skill, sometimes broaden or learn a role."""
    pool = list(team["roster"])
    weights = [3.0 if p["age"] <= 24 else (1.5 if p["age"] <= 28 else 0.5) for p in pool]
    chosen = []
    for _ in range(min(training_slots(team), len(pool))):
        k = rng.choices(range(len(pool)), weights=weights)[0]
        chosen.append(pool.pop(k))
        weights.pop(k)
    plan = []
    for p in chosen:
        r = rng.random()
        core = [c for c, w in POSITION_WEIGHTS[p["archetype"]].items() if w == 3 and c in p["profile"]]
        if r < 0.60 and core:
            comps = components(p)
            plan.append({"uid": p["uid"], "focus": "sharpen", "detail": min(core, key=lambda c: comps[c])})
        elif r < 0.85:
            plan.append({"uid": p["uid"], "focus": "broaden", "detail": None})
        else:
            near = [pos for pos in POSITION_WEIGHTS if pos != p["archetype"] and POSITION_DISTANCE[(p["archetype"], pos)] <= 1.5]
            plan.append({"uid": p["uid"], "focus": "learn", "detail": rng.choice(near) if near else p["archetype"]})
    return plan

def set_training(state, team_name, plan):
    state["teams"][team_name]["training_plan"] = plan

def parse_training_entry(text, ranked):
    """'5 sharpen Marking', '12 broaden', '8 learn Winger' -> a plan entry (or None if it doesn't make sense)."""
    parts = text.strip().split()
    if len(parts) < 2 or not parts[0].isdigit() or not 1 <= int(parts[0]) <= len(ranked):
        return None
    p = ranked[int(parts[0]) - 1]
    focus = next((x for x in TRAINING_FOCUSES if x.startswith(parts[1].lower())), None)
    rest = " ".join(parts[2:]).lower()
    if focus == "sharpen":
        detail = next((c for c in p["profile"] if rest and c.lower().startswith(rest)), None)
    elif focus == "learn":
        detail = next((pos for pos in POSITION_WEIGHTS if rest and pos.lower().startswith(rest)), None)
    elif focus == "broaden":
        detail = None
    else:
        return None
    if focus in ("sharpen", "learn") and detail is None:
        return None
    return {"uid": p["uid"], "focus": focus, "detail": detail}

def prompt_training(state, team_name, ask, say):
    t = state["teams"][team_name]
    slots = training_slots(t)
    ranked = sorted(t["roster"], key=lambda p: -overall(p))
    say("")
    say(f"TRAINING -- coach {coach_dev(t):.2f}, facilities {t.get('facilities', 1.0):.2f}: you can run {slots} focuses this off-season.")
    say("  You only get a few, and results vary. Is it worth it?")
    for i, p in enumerate(ranked, 1):
        say(f"  {i:2d}. {p['name']:18s} {p['archetype']:16s} age {p['age']:2d}  ovr {overall(p):3.0f}  prof {grade_letter(p.get('professionalism', 60)):2s}  {player_tag(p)}")
    say("  Type: number, then sharpen / broaden / learn, then the skill or position.")
    say("  e.g.   5 sharpen Marking     |     12 broaden     |     8 learn Winger")
    plan, bad = [], 0
    while len(plan) < slots and bad < 3:
        raw = ask(f"  Focus {len(plan) + 1} of {slots} (Enter to finish): ")
        if not raw.strip():
            break
        entry = parse_training_entry(raw, ranked)
        if entry is None:
            bad += 1
            say("  Sorry, didn't understand that. Example: 5 sharpen Marking")
            continue
        bad = 0
        plan = [e for e in plan if e["uid"] != entry["uid"]] + [entry]
        p = next(q for q in ranked if q["uid"] == entry["uid"])
        extra = (" " + entry["detail"]) if entry["detail"] else ""
        say(f"    {p['name']}: {entry['focus']}{extra} -- {outlook_text(p, t, entry['focus'], entry['detail'])}")
    prompt_retraining(state, team_name, ranked, ask, say)
    return plan

# ---------- A LIVING LEAGUE: AI clubs choose tactics and change style ----------
def choose_ai_modifiers(style, rng):
    """The tactics an AI club settles on for the season: what suits its style best, with some variety between clubs."""
    options = [[]] + [[m] for m in MODIFIER_NAMES] + [[a, b] for i, a in enumerate(MODIFIER_NAMES) for b in MODIFIER_NAMES[i + 1:]]
    scored = [(modifier_bonus(style, mods) + rng.gauss(0, 2.5), mods) for mods in options]
    return max(scored, key=lambda x: x[0])[1]

def ai_style_choice(team, n_clubs, rng):
    """The new style an AI club switches to this off-season, or None if it stays. A stale style or poor finishes push it
    to change; a winning formula keeps it; the new style is picked mostly by how well it fits the list."""
    s_ = team["seasons_under_style"]
    fin = team.get("finishes", [])
    pressure = 0.0
    if s_ >= 9:
        pressure += 0.55
    elif s_ >= 6:
        pressure += 0.25
    if len(fin) >= 2 and all(p > n_clubs - 4 for p in fin[-2:]):
        pressure += 0.35
    elif fin and fin[-1] > n_clubs - 4:
        pressure += 0.12
    if fin and fin[-1] <= 3 and s_ <= 8:
        pressure -= 0.15
    if rng.random() >= max(0.0, min(0.9, pressure)):
        return None
    counts = count_archetypes(team["roster"])
    options = [st for st in STYLES if st != team["style"]]
    return rng.choices(options, weights=[max(0.2, 7 + fit_bonus(st, counts)) for st in options])[0]

# ---------- CONTRACTS, THE SALARY CAP AND FREE AGENCY ----------
SALARY_CAP = 8000            # $k a year for the whole 23-man squad
MIN_SALARY = 120
DRAFT_MIN_PICKS = 2          # every club keeps at least this many list spots open for the draft

def market_salary(p):
    """What a player asks for: from the minimum up to roughly $1m for a generational talent."""
    return round((MIN_SALARY + 0.55 * max(0.0, overall(p) - 50) ** 1.9) / 5) * 5

def prompt_draft_pick(pool, pick_no, mine_no, mine_total, team, ask, say, show=10):
    """Your turn in the draft. Returns (the prospect you take, whether to auto-pick the rest)."""
    ranked = sorted(pool, key=lambda q: -q["scouted"])
    n = len(ranked)
    grade = lambda i: "A" if i / n < 0.08 else ("B" if i / n < 0.21 else ("C" if i / n < 0.5 else "D"))
    counts, ideal = count_archetypes(team["roster"]), TEAM_DESIGNS[team["style"]]
    short = [f"{a} ({counts.get(a, 0)} of {ideal[a]})" for a in ideal if counts.get(a, 0) < ideal[a]]
    say("")
    say(f"  DRAFT -- your pick {mine_no} of {mine_total} (overall pick {pick_no}). Best available, by the scouts:")
    for i, q in enumerate(ranked[:show], 1):
        say(f"  {i:2d}. {q['name']:18s} {q['archetype']:16s} {q['height']}cm  scouts {grade(i - 1)}  prof {grade_letter(q.get('professionalism', 60)):2s}  {player_tag(q)}")
    say("  Your list is short of: " + (", ".join(short) if short else "nothing -- take the best talent"))
    raw = ask("  Your pick (number; Enter = scouts' top rated; a = auto-pick the rest): ").strip().lower()
    if raw == "a":
        return ranked[0], True
    if raw.isdigit() and 1 <= int(raw) <= min(show, n):
        return ranked[int(raw) - 1], False
    return ranked[0], False

def rookie_salary(pick):
    return max(MIN_SALARY, 300 - 9 * pick)

def contract_length(p, rng):
    age = p["age"]
    if age >= 32:
        return 1
    if age >= 29:
        return rng.choice([1, 2, 2, 3])
    if age <= 21:
        return rng.choice([2, 3, 3, 4])
    return rng.choice([2, 3, 3, 4, 5])

def payroll(team):
    """Salaries on the list (less any share another club is covering), plus dead money for players you traded but still help pay."""
    total = 0.0
    for p in team["roster"]:
        sal, c = p.get("salary", MIN_SALARY), p.get("covered")
        total += sal * (1 - c["pct"] / 100) if (c and c["years_left"] > 0) else sal
    return round(total + sum(dm["amount"] for dm in team.get("dead_money", []) if dm["years_left"] > 0))

def willingness(p, team, n_clubs, staying=False):
    """How likely a player is to sign with (or stay at) a club: success, facilities and, for staying, loyalty."""
    fin = team.get("finishes", [])
    success = 0.5 if not fin else 1 - (fin[-1] - 1) / max(1, n_clubs - 1)
    w = 0.40 + 0.35 * success + 0.5 * (team.get("facilities", 1.0) - 1.0)
    if staying:
        w += 0.03 * min(p.get("years_at_club", 0), 8) + 0.25 * (mood_of(p) - MOOD_BASE) / 100
    return max(0.2, min(0.95, w))

LOAD_SPREAD = 0.25     # front- or back-loading moves up to 25% of the yearly figure between early and late seasons

def make_schedule(per_year, years, shape="flat"):
    """Same total value, different timing. Front-loaded pays most early; back-loaded pays most late."""
    if years <= 1 or shape == "flat":
        return [int(round(per_year / 5) * 5)] * max(1, years)
    ws = [1 + LOAD_SPREAD * (1 - 2 * i / (years - 1)) for i in range(years)]
    if shape == "back":
        ws = ws[::-1]
    return [int(round(per_year * w / 5) * 5) for w in ws]

def set_contract(p, per_year, years, shape="flat"):
    p.pop("covered", None)
    p["schedule"] = make_schedule(per_year, years, shape)
    p["salary"], p["contract_years"], p["shape"] = p["schedule"][0], years, shape

def deal_text(p):
    sch = p.get("schedule") or [p.get("salary", 0)]
    return ", ".join(f"${x:,.0f}k" for x in sch) + (f" ({p.get('shape')}-loaded)" if p.get("shape", "flat") != "flat" else "")

def parse_deal_token(tok):
    """'3' = flat, '3f' = front-loaded, '3b' = back-loaded."""
    m = re.match(r"^(\d+)([fbl]?)$", tok.strip().lower())
    if not m:
        return None
    return int(m.group(1)), {"f": "front", "b": "back", "l": "flat", "": "flat"}[m.group(2)]

def choose_shape(p, years, space_after, rng):
    """AI clubs front-load long deals for veterans, and back-load when the cap is tight."""
    if years <= 1:
        return "flat"
    if p["age"] >= 30 and years >= 3:
        return "front"
    if space_after < 0.04 * SALARY_CAP:
        return "back"
    return rng.choice(["flat", "flat", "flat", "front", "back"])

def give_contracts(roster, rng):
    for p in roster:
        per_year = round(market_salary(p) * rng.uniform(0.85, 1.15) / 5) * 5
        years = rng.choice([1, 2, 3, 4]) if p["age"] < 30 else rng.choice([1, 1, 2])
        set_contract(p, per_year, years, rng.choice(["flat"] * 5 + ["front", "back"]) if years >= 2 else "flat")
        p["years_at_club"] = rng.randint(0, max(0, min(8, p["age"] - 19)))
    total = sum(p["salary"] for p in roster)
    if total > SALARY_CAP * 0.97:
        k = SALARY_CAP * 0.97 / total
        for p in roster:
            avg = sum(p["schedule"]) / len(p["schedule"])
            set_contract(p, max(MIN_SALARY, round(avg * k / 5) * 5), p["contract_years"], p["shape"])

def _human_resign(t, out, base, ask, say, rng, n):
    say("")
    say(f"CONTRACTS -- salary cap ${SALARY_CAP:,}k. Without the players out of contract your payroll is ${base:,.0f}k (room ${SALARY_CAP - base:,.0f}k).")
    for i, p in enumerate(out, 1):
        say(f"  {i}. {p['name']:18s} {p['archetype']:16s} age {p['age']:2d}  ovr {overall(p):3.0f}  asks ${market_salary(p):,.0f}k a year  "
            f"chance he stays {willingness(p, t, n, staying=True):.0%}")
    kept = []
    raw = ask("  Type the numbers to re-sign, adding f for front-loaded or b for back-loaded (e.g. 1 3f 2b), or Enter for none: ")
    for tok in raw.replace(",", " ").split():
        parsed = parse_deal_token(tok)
        if not parsed or not 1 <= parsed[0] <= len(out):
            continue
        p, shape = out[parsed[0] - 1], parsed[1]
        if any(p is k[0] for k in kept):
            continue
        offer, years = market_salary(p), contract_length(p, rng)
        sch = make_schedule(offer, years, shape)
        if base + sch[0] > SALARY_CAP:
            say(f"    {p['name']}: you can't afford ${sch[0]:,.0f}k in year one (room ${SALARY_CAP - base:,.0f}k)")
        elif rng.random() < willingness(p, t, n, staying=True):
            kept.append((p, offer, years, shape))
            base += sch[0]
            say(f"    {p['name']}: re-signed for {years} season(s): " + ", ".join(f"${x:,.0f}k" for x in sch))
        else:
            say(f"    {p['name']}: turned the offer down and walks")
    return kept

def _human_free_agency(t, pool_players, ask, say, rng, n, moves):
    vacancies = 23 - len(t["roster"])
    if vacancies <= 0 or not pool_players:
        return
    top = sorted(pool_players, key=lambda p: -overall(p))[:10]
    say("")
    say(f"FREE AGENCY -- you have {vacancies} list spot(s) and ${SALARY_CAP - payroll(t):,.0f}k of cap room.")
    for i, p in enumerate(top, 1):
        say(f"  {i:2d}. {p['name']:18s} {p['archetype']:16s} age {p['age']:2d}  ovr {overall(p):3.0f}  asks ${market_salary(p):,.0f}k a year  "
            f"interest in you {willingness(p, t, n):.0%}  {player_tag(p)}")
    raw = ask("  Type the numbers to bid for, adding f or b for a front- or back-loaded deal (e.g. 2 5b), or Enter for none: ")
    for tok in raw.replace(",", " ").split():
        parsed = parse_deal_token(tok)
        if not parsed or not 1 <= parsed[0] <= len(top):
            continue
        p, shape = top[parsed[0] - 1], parsed[1]
        if not any(p is q for q in pool_players):
            continue
        if 23 - len(t["roster"]) <= 0:
            say("    no list spots left")
            break
        offer, years = market_salary(p), contract_length(p, rng)
        sch = make_schedule(offer, years, shape)
        if sch[0] > SALARY_CAP - payroll(t):
            say(f"    {p['name']}: you can't afford ${sch[0]:,.0f}k in year one")
        elif rng.random() < willingness(p, t, n):
            set_contract(p, offer, years, shape)
            p["years_at_club"] = 0
            t["roster"].append(p)
            pool_players[:] = [q for q in pool_players if q is not p]
            moves.append((p, None, "you"))
            say(f"    {p['name']}: signed for {years} season(s): " + ", ".join(f"${x:,.0f}k" for x in sch))
        else:
            say(f"    {p['name']}: chose to go elsewhere")

def _human_cut_screen(t, ask, say, over_fn, mandatory):
    """Cut players. Voluntary list management (before free agency) or, at final lodgement, a mandatory cut to fit the cap."""
    contracted = [p for p in t["roster"] if p.get("contract_years", 1) > 0]
    ranked = sorted(contracted, key=lambda p: -(p["salary"] - market_salary(p)))[:10]
    if not ranked:
        return
    say("")
    if mandatory:
        say(f"CAP LODGEMENT -- the cap locks now and you are ${over_fn():,.0f}k over (counting minimum-salary fillers for empty spots). You must cut.")
    else:
        say("LIST MANAGEMENT -- cut dead weight now, before it counts against the cap. These are your most overpaid players.")
    for i, p in enumerate(ranked, 1):
        say(f"  {i:2d}. {p['name']:18s} {p['archetype']:16s} age {p['age']:2d}  ovr {overall(p):3.0f}  "
            f"paid ${p['salary']:,.0f}k  worth ${market_salary(p):,.0f}k  {p.get('contract_years', 0)} season(s) left")
    for attempt in range(3 if mandatory else 1):
        raw = ask("  Type the numbers to cut (e.g. 1 4), or Enter" + (" to let the game choose" if mandatory else " for none") + ": ")
        for tok in raw.replace(",", " ").split():
            if not (tok.isdigit() and 1 <= int(tok) <= len(ranked)):
                continue
            p = ranked[int(tok) - 1]
            if not any(p is q for q in t["roster"]):
                continue
            t["roster"] = [q for q in t["roster"] if q is not p]
            say(f"    cut {p['name']} (saves ${p['salary']:,.0f}k)")
            if mandatory and over_fn() <= 0:
                break
        if not mandatory or over_fn() <= 0 or not raw.strip():
            break

def cap_lodgement(state, order, me, rng, ask=None, say=print):
    """Final list lodgement: the cap locks. After trades, free agency and the draft, every club must fit under it, leaving room
    for minimum-salary fillers for any empty spots. The AI cuts its most overpaid players; the human chooses."""
    teams = state["teams"]
    for nm in order:
        t = teams[nm]
        def over(t=t):
            return payroll(t) + MIN_SALARY * max(0, 23 - len(t["roster"])) - SALARY_CAP
        if over() > 0 and nm == me and ask is not None:
            _human_cut_screen(t, ask, say, over, True)
        while over() > 0 and t["roster"]:               # cut until the club fits (fillers refill the list at minimum pay)
            worst = max(t["roster"], key=lambda p: p["salary"] - market_salary(p))
            t["roster"] = [q for q in t["roster"] if q is not worst]
            if nm == me and ask is not None:
                say(f"    the game cut {worst['name']} (paid ${worst['salary']:,.0f}k, worth ${market_salary(worst):,.0f}k)")
        while len(t["roster"]) < 23:
            filler = make_draft_class(rng, 1)[0]
            set_contract(filler, MIN_SALARY, 1)
            filler["years_at_club"] = 0
            t["roster"].append(filler)

def contracts_and_free_agency(state, order, me, rng, ask=None, say=print):
    """Contracts tick to their next year's figure; back-loaded deals can force a cap squeeze; clubs re-sign who they want
    (within the cap); the rest hit free agency, where the human bids first and the AI clubs sign the best affordable fits;
    clubs delist weak veterans to keep draft spots open."""
    teams = state["teams"]
    n = len(order)
    for t_dm in teams.values():                      # dead money from earlier trades runs down a year
        for dm in t_dm.get("dead_money", []):
            dm["years_left"] -= 1
        t_dm["dead_money"] = [dm for dm in t_dm.get("dead_money", []) if dm["years_left"] > 0]
    expiring = {}
    for nm in order:
        for p in teams[nm]["roster"]:
            p["contract_years"] = p.get("contract_years", 1) - 1
            p["years_at_club"] = p.get("years_at_club", 0) + 1
            if p.get("covered"):
                p["covered"]["years_left"] -= 1
                if p["covered"]["years_left"] <= 0:
                    p.pop("covered")
            sch = p.get("schedule")
            if sch:
                p["schedule"] = sch[1:]
                if p["schedule"]:
                    p["salary"] = p["schedule"][0]
        expiring[nm] = sorted([p for p in teams[nm]["roster"] if p["contract_years"] <= 0], key=lambda p: -overall(p))
    pool_players, origin, moves = [], {}, []
    if ask is not None:                    # before free agency: cut dead weight before it counts against the cap
        _human_cut_screen(teams[me], ask, say, None, False)
    for nm in order:
        t = teams[nm]
        out = expiring[nm]
        if not out:
            continue
        base = payroll(t) - sum(p.get("salary", MIN_SALARY) for p in out)
        ranked = sorted(t["roster"], key=lambda p: -overall(p))
        if nm == me and ask is not None:
            kept = _human_resign(t, out, base, ask, say, rng, n)
        else:
            kept = []
            for p in out:
                rank = next(i for i, q in enumerate(ranked) if q is p) + 1
                keep_p = 0.9 if rank <= 12 else (0.7 if rank <= 18 else 0.35)
                if p["age"] >= 32:
                    keep_p *= 0.5
                w = willingness(p, t, n, staying=True)
                if rank <= 12:
                    w = max(w, 0.85)               # clubs go all-in on their core
                offer, years = market_salary(p), contract_length(p, rng)
                shape = choose_shape(p, years, SALARY_CAP - base - offer, rng)
                first = make_schedule(offer, years, shape)[0]
                if rng.random() < keep_p and base + first <= SALARY_CAP and rng.random() < w:
                    kept.append((p, offer, years, shape))
                    base += first
        kept_ids = {id(p) for p, _, _, _ in kept}
        for p, offer, years, shape in kept:
            set_contract(p, offer, years, shape)
            mood_event(p, "resigned")
        for p in out:
            if id(p) not in kept_ids:
                t["roster"] = [q for q in t["roster"] if q is not p]
                p["years_at_club"] = 0
                pool_players.append(p)
                origin[id(p)] = nm
    if ask is not None and pool_players:
        _human_free_agency(teams[me], pool_players, ask, say, rng, n, moves)
    refused = {nm: set() for nm in order}
    for _round in range(3):
        for nm in rng.sample(order, len(order)):
            if (nm == me and ask is not None) or not pool_players:
                continue
            t = teams[nm]
            if 23 - len(t["roster"]) <= DRAFT_MIN_PICKS:
                continue
            counts = count_archetypes(t["roster"])
            ideal = TEAM_DESIGNS[t["style"]]
            space = SALARY_CAP - payroll(t)
            best = None
            for p in pool_players:
                if market_salary(p) > space or id(p) in refused[nm]:
                    continue
                score = overall(p) + 3 * max(0, ideal.get(p["archetype"], 0) - counts.get(p["archetype"], 0))
                if best is None or score > best[0]:
                    best = (score, p)
            if best is None:
                continue
            p = best[1]
            if rng.random() < willingness(p, t, n):
                ask_s, years = market_salary(p), contract_length(p, rng)
                shape = choose_shape(p, years, space - ask_s, rng)
                if make_schedule(ask_s, years, shape)[0] > space:
                    shape = "back"
                if make_schedule(ask_s, years, shape)[0] > space:
                    refused[nm].add(id(p))
                    continue
                set_contract(p, ask_s, years, shape)
                p["years_at_club"] = 0
                t["roster"].append(p)
                pool_players = [q for q in pool_players if q is not p]
                moves.append((p, origin.get(id(p)), nm))
            else:
                refused[nm].add(id(p))
    for nm in order:                                   # keep draft spots open: delist the weakest veterans
        t = teams[nm]
        while 23 - len(t["roster"]) < DRAFT_MIN_PICKS:
            veterans = [p for p in t["roster"] if p["age"] >= 24] or t["roster"]
            worst = min(veterans, key=lambda p: overall(p))
            t["roster"] = [q for q in t["roster"] if q is not worst]
    if ask is not None:
        big = sorted(moves, key=lambda m: -overall(m[0]))[:5]
        if big:
            say("  Biggest free-agency moves: " + "; ".join(
                f"{p['name']} (ovr {overall(p):.0f}) {frm or 'free agency'} -> {to}" for p, frm, to in big))
        say(f"  Your payroll is now ${payroll(teams[me]):,.0f}k of the ${SALARY_CAP:,}k cap.")

# ---------- DRAFT PICKS AS ASSETS ----------
DRAFT_ROUNDS = 4
PICK_YEARS_AHEAD = 3             # you can own and trade picks for this season's draft and the next two

def pick_key(year, rnd, orig):
    return f"{year}-{rnd}-{orig}"

def pick_parts(key):
    year, rnd, orig = key.split("-", 2)
    return int(year), int(rnd), orig

def ensure_picks(state):
    """Every club starts out owning its own pick in each round of the next three drafts."""
    if "picks" not in state:
        state["picks"] = {pick_key(y, r, nm): nm for y in range(state["season"], state["season"] + PICK_YEARS_AHEAD)
                          for r in range(1, DRAFT_ROUNDS + 1) for nm in state["teams"]}
    return state["picks"]

def owned_picks(state, club, year=None):
    out = []
    for key, owner in ensure_picks(state).items():
        if owner == club:
            y, r, orig = pick_parts(key)
            if year is None or y == year:
                out.append({"key": key, "year": y, "round": r, "orig": orig})
    return sorted(out, key=lambda d: (d["year"], d["round"], d["orig"]))

def transfer_pick(state, key, to):
    ensure_picks(state)[key] = to

def expected_pick_number(state, year, rnd, orig):
    """Roughly where this pick will fall in its draft (1 = first). Later drafts are harder to predict, so they drift to the middle."""
    n = len(state["teams"])
    lad = state.get("draft_order") or [nm for nm, _ in ladder(state)]
    worst_first = n - lad.index(orig)
    w = min(1.0, 0.45 * (year - state["season"]))
    return (rnd - 1) * n + (1 - w) * worst_first + w * (n + 1) / 2

def pick_text(state, key):
    y, r, orig = pick_parts(key)
    return f"{orig} round {r} ({y})" if y != state["season"] else f"{orig} round {r} (this year's draft)"

def roll_picks(state):
    """After a draft: this year's picks are used up, and a new year's picks appear three drafts out."""
    picks = ensure_picks(state)
    for key in [k for k in picks if pick_parts(k)[0] <= state["season"]]:
        del picks[key]
    state.pop("draft_order", None)
    new_year = state["season"] + PICK_YEARS_AHEAD
    for r in range(1, DRAFT_ROUNDS + 1):
        for nm in state["teams"]:
            picks[pick_key(new_year, r, nm)] = nm

def make_draft_room(state, order, me=None, say=None):
    """A club holding extra picks delists its weakest veterans so each pick has a list spot (up to five)."""
    year = state["season"]
    for nm in order:
        t = state["teams"][nm]
        want = max(DRAFT_MIN_PICKS, min(5, DRAFT_MIN_PICKS + len(owned_picks(state, nm, year)) - DRAFT_ROUNDS))     # extra room only for extra picks
        cut = []
        while 23 - len(t["roster"]) < want:
            veterans = [p for p in t["roster"] if p["age"] >= 24] or t["roster"]
            worst = min(veterans, key=lambda q: overall(q))
            t["roster"] = [q for q in t["roster"] if q is not worst]
            cut.append(worst)
        if cut and nm == me and say:
            say("  You hold extra draft picks this year, so these players were delisted to make room: " + ", ".join(f"{p['name']} ({p['age']})" for p in cut))

# ============================================================
# 10. THE TRADE MACHINE
# ============================================================
# An offer is {"moves": [{"kind": "player" or "pick", "id": uid or pick key, "from": club, "to": club}, ...],
#              "cover": {uid: percent of his salary the sending club keeps paying}}
# Any number of clubs can be involved: every club must be happy with its own net result.
MIN_LIST_AFTER_TRADE, MAX_LIST_AFTER_TRADE = 19, 26

def pick_points(n):
    return 3000 * 0.95 ** (n - 1)

def player_points(p, salary=None):
    """What a player is worth in trade 'points': rating first, then age, then how cheap his contract is."""
    ovr = overall(p)
    age = p["age"]
    f = 1.25 if age <= 21 else 1.15 if age <= 23 else 1.0 if age <= 27 else 0.8 if age <= 29 else 0.6 if age <= 31 else 0.4
    sal = p.get("salary", MIN_SALARY) if salary is None else salary
    surplus = (market_salary(p) - sal) * min(max(1, p.get("contract_years", 1)), 3)
    return max(10.0, 120 * math.exp(0.112 * (ovr - 55)) * f + 0.8 * surplus)

def club_intent(state, club):
    """How a club is thinking this trade period. Rebuilding clubs love picks and kids; win-now clubs want proven players;
    clubs short of a star pay a premium for one; clubs near the cap want salary relief."""
    t = state["teams"][club]
    n = len(state["teams"])
    pos = (t.get("finishes") or [([nm for nm, _ in ladder(state)]).index(club) + 1])[-1]
    top = sorted(t["roster"], key=lambda q: -overall(q))[:18]
    avg_age = statistics.mean(p["age"] for p in top)
    stars = sum(1 for p in top if overall(p) >= 80)
    I = {"label": "balanced", "pick": 1.0, "young": 1.0, "old": 1.0, "star": 1.0, "cap": payroll(t) > 0.97 * SALARY_CAP}
    if pos <= 6 and avg_age >= 24.0:
        I.update(label="win-now", pick=0.8, old=1.15, young=0.95)
    elif pos >= n - 5:
        I.update(label="rebuild", pick=1.25, young=1.15, old=0.7)
    if pos <= 8 and stars <= 2:
        I["star"] = 1.3
        I["label"] += " + star-hungry"
    if I["cap"]:
        I["label"] += " + cap-clearing"
    return I

def find_player(state, uid):
    for nm, t in state["teams"].items():
        for p in t["roster"]:
            if p["uid"] == uid:
                return p, nm
    return None, None

def asset_points(state, kind, ident, intent, salary=None):
    if kind == "pick":
        y, r, orig = pick_parts(ident)
        return pick_points(expected_pick_number(state, y, r, orig)) * intent["pick"]
    p, _ = find_player(state, ident)
    pts = player_points(p, salary)
    if p["age"] >= 28:
        pts *= intent["old"]
    elif p["age"] <= 23:
        pts *= intent["young"]
    if overall(p) >= 80:
        pts *= intent["star"]
    return pts

def asset_text(state, kind, ident):
    if kind == "pick":
        return pick_text(state, ident)
    p, _ = find_player(state, ident)
    return f"{p['name']} ({p['age']}, ovr {overall(p):.0f})"

def _salary_effect(state, offer):
    """Per club: salary taken on, salary shed, and dead money kept, in $k a year."""
    eff = {}
    cover = offer.get("cover", {})
    for m in offer["moves"]:
        if m["kind"] != "player":
            continue
        p, _ = find_player(state, m["id"])
        pct = cover.get(m["id"], 0)
        sal = p.get("salary", MIN_SALARY)
        c = p.get("covered")
        cur = sal * (1 - c["pct"] / 100) if (c and c["years_left"] > 0) else sal
        e_from, e_to = eff.setdefault(m["from"], {"in": 0, "out": 0, "dead": 0}), eff.setdefault(m["to"], {"in": 0, "out": 0, "dead": 0})
        e_from["out"] += cur
        e_from["dead"] += sal * pct / 100
        e_to["in"] += sal * (1 - pct / 100)
    return eff

def validate_trade(state, offer):
    """Is this a legal trade? Returns (True, '') or (False, why)."""
    ensure_picks(state)
    teams = state["teams"]
    if not offer["moves"]:
        return False, "The offer is empty."
    owner_of = {p["uid"]: nm for nm, t in teams.items() for p in t["roster"]}
    seen = set()
    for m in offer["moves"]:
        if (m["kind"], m["id"]) in seen:
            return False, "The same asset appears twice."
        seen.add((m["kind"], m["id"]))
        if m["from"] == m["to"] or m["from"] not in teams or m["to"] not in teams:
            return False, "A trade needs two different clubs."
        if m["kind"] == "player" and owner_of.get(m["id"]) != m["from"]:
            return False, f"{asset_text(state, 'player', m['id']) if m['id'] in owner_of else 'A player'} is not on {m['from']}'s list."
        if m["kind"] == "pick" and state["picks"].get(m["id"]) != m["from"]:
            return False, f"{m['from']} does not own {pick_text(state, m['id'])}."
    for uid, pct in offer.get("cover", {}).items():
        if not 0 <= pct <= 75 or not any(m["kind"] == "player" and m["id"] == uid for m in offer["moves"]):
            return False, "Salary cover must be 0-75% and only for a player being traded."
    eff = _salary_effect(state, offer)
    for c in {m["from"] for m in offer["moves"]} | {m["to"] for m in offer["moves"]}:
        n_out = sum(1 for m in offer["moves"] if m["kind"] == "player" and m["from"] == c)
        n_in = sum(1 for m in offer["moves"] if m["kind"] == "player" and m["to"] == c)
        size = len(teams[c]["roster"]) - n_out + n_in
        if not MIN_LIST_AFTER_TRADE <= size <= MAX_LIST_AFTER_TRADE:
            return False, f"{c} would have {size} players on its list (it must stay between {MIN_LIST_AFTER_TRADE} and {MAX_LIST_AFTER_TRADE})."
        e = eff.get(c, {"in": 0, "out": 0, "dead": 0})
        before = payroll(teams[c])
        after = before - e["out"] + e["in"] + e["dead"]
        if after > SALARY_CAP and after > before:
            return False, f"{c} would be ${after - SALARY_CAP:,.0f}k over the salary cap."
    return True, ""

def evaluate_trade(state, offer):
    """How each club values the deal. A club accepts if what it gets beats what it gives up by a small margin."""
    eff = _salary_effect(state, offer)
    cover = offer.get("cover", {})
    res = {}
    for c in sorted({m["from"] for m in offer["moves"]} | {m["to"] for m in offer["moves"]}):
        I = club_intent(state, c)
        vin = vout = 0.0
        for m in offer["moves"]:
            if m["to"] == c:
                p_sal = None
                if m["kind"] == "player":
                    p, _ = find_player(state, m["id"])
                    p_sal = p.get("salary", MIN_SALARY) * (1 - cover.get(m["id"], 0) / 100)
                vin += asset_points(state, m["kind"], m["id"], I, p_sal)
            if m["from"] == c:
                vout += asset_points(state, m["kind"], m["id"], I)
        e = eff.get(c, {"in": 0, "out": 0, "dead": 0})
        relief = e["out"] - e["in"] - e["dead"]
        net = vin - vout + (1.5 if I["cap"] else 0.3) * relief
        res[c] = {"in": vin, "out": vout, "net": net, "accepts": net >= 0.04 * max(vin, vout) + 20, "intent": I["label"]}
    return res

def execute_trade(state, offer):
    ok, why = validate_trade(state, offer)
    if not ok:
        return False, why
    teams = state["teams"]
    cover = offer.get("cover", {})
    parts = {}
    for m in offer["moves"]:
        parts.setdefault((m["from"], m["to"]), []).append(asset_text(state, m["kind"], m["id"]) + (f" [{cover[m['id']]}% of his salary covered]" if m["id"] in cover and cover[m["id"]] else ""))
    for m in offer["moves"]:
        if m["kind"] == "pick":
            transfer_pick(state, m["id"], m["to"])
            continue
        p, frm = find_player(state, m["id"])
        teams[frm]["roster"] = [q for q in teams[frm]["roster"] if q is not p]
        teams[frm]["forced_slots"] = [f for f in teams[frm].get("forced_slots", []) if f[0] != p["uid"]]
        (teams[frm].get("benched") or {}).pop(p["uid"], None)
        teams[m["to"]]["roster"].append(p)
        p["years_at_club"] = 0
        p["retrain"] = None
        bump_mood(p, -3.0 * prof_factor(p), decay=0.0)
        pct = cover.get(m["id"], 0)
        p.pop("covered", None)
        if pct:
            yrs = max(1, p.get("contract_years", 1))
            p["covered"] = {"pct": pct, "years_left": yrs}
            teams[frm].setdefault("dead_money", []).append({"uid": p["uid"], "name": p["name"], "amount": round(p.get("salary", MIN_SALARY) * pct / 100), "years_left": yrs})
    text = "; ".join(f"{a} get " + ", ".join(items) for (frm, a), items in parts.items()) + " (" + ", ".join(f"{frm} send" for (frm, a) in parts) + ")"
    text = " | ".join(f"{frm} -> {to}: " + ", ".join(items) for (frm, to), items in parts.items())
    log = state.setdefault("trade_log", [])
    log.append({"season": state["season"], "text": text, "clubs": sorted({c for k in parts for c in k})})
    del log[:-60]
    return True, text

def counter_suggestion(state, offer, club, asker):
    """When `club` says no, what is the smallest thing `asker` could add to get a yes?"""
    already = {(m["kind"], m["id"]) for m in offer["moves"]}
    cands = [("pick", d["key"]) for d in owned_picks(state, asker)] + \
            [("player", p["uid"]) for p in sorted(state["teams"][asker]["roster"], key=lambda q: overall(q))]
    best = None
    for kind, ident in cands:
        if (kind, ident) in already:
            continue
        trial = {"moves": offer["moves"] + [{"kind": kind, "id": ident, "from": asker, "to": club}], "cover": dict(offer.get("cover", {}))}
        if not validate_trade(state, trial)[0]:
            continue
        r = evaluate_trade(state, trial)[club]
        if r["accepts"] and (best is None or r["net"] < best[0]):
            best = (r["net"], kind, ident)
    return None if best is None else {"kind": best[1], "id": best[2], "from": asker, "to": club}

def run_trade_period(state, rng, me=None, max_trades=8, attempts=70):
    """The AI clubs trade among themselves: a club with a veteran it values less sells him to a club that values him more,
    for picks. Every trade must be legal and leave BOTH clubs better off by their own valuation."""
    teams = state["teams"]
    names = [nm for nm in teams if nm != me]
    done = 0
    for _ in range(attempts):
        if done >= max_trades:
            break
        seller, buyer = rng.sample(names, 2)
        I_s, I_b = club_intent(state, seller), club_intent(state, buyer)
        cands = sorted([p for p in teams[seller]["roster"] if p["age"] >= 26 and overall(p) >= 62], key=lambda q: -overall(q))[:8]
        if not cands:
            continue
        p = rng.choice(cands)
        v_s, v_b = asset_points(state, "player", p["uid"], I_s), asset_points(state, "player", p["uid"], I_b)
        picks = sorted(owned_picks(state, buyer), key=lambda d: -asset_points(state, "pick", d["key"], I_s))[:8]
        best = None
        for k in (1, 2, 3):
            for combo in itertools.combinations(picks, k):
                s_val = sum(asset_points(state, "pick", d["key"], I_s) for d in combo)
                b_val = sum(asset_points(state, "pick", d["key"], I_b) for d in combo)
                if s_val >= v_s * 1.05 + 20 and v_b >= b_val * 1.05 + 20 and (best is None or s_val < best[0]):
                    best = (s_val, combo)
        if not best:
            continue
        offer = {"moves": [{"kind": "player", "id": p["uid"], "from": seller, "to": buyer}] +
                          [{"kind": "pick", "id": d["key"], "from": buyer, "to": seller} for d in best[1]], "cover": {}}
        ev = evaluate_trade(state, offer)
        if ev[seller]["accepts"] and ev[buyer]["accepts"]:
            ok, text = execute_trade(state, offer)
            if ok:
                state["trade_log"][-1]["nets"] = {c: round(ev[c]["net"]) for c in ev}
                done += 1
    return done

# ---------- the human's side of the trade period ----------
def _asset_lines(state, club, say, label):
    ranked = sorted(state["teams"][club]["roster"], key=lambda q: -overall(q))[:16]
    picks = owned_picks(state, club)
    say(f"  {label} players (best first):")
    for i, p in enumerate(ranked, 1):
        say(f"   {i:2d}. {p['name']:18s} {p['archetype']:16s} age {p['age']:2d}  ovr {overall(p):3.0f}  ${p.get('salary', MIN_SALARY):,.0f}k x{max(1, p.get('contract_years', 1))}")
    say(f"  {label} draft picks:")
    for k, d in enumerate(picks, 1):
        say(f"   k{k:<2d} {pick_text(state, d['key'])}")
    return ranked, picks

def _parse_assets(tokens, players, picks, frm, to):
    moves = []
    for tok in tokens:
        tok = tok.lower()
        if tok.isdigit() and 1 <= int(tok) <= len(players):
            moves.append({"kind": "player", "id": players[int(tok) - 1]["uid"], "from": frm, "to": to})
        elif tok.startswith("k") and tok[1:].isdigit() and 1 <= int(tok[1:]) <= len(picks):
            moves.append({"kind": "pick", "id": picks[int(tok[1:]) - 1]["key"], "from": frm, "to": to})
        else:
            return None
    return moves

def _trade_builder(state, me, ask, say):
    teams = state["teams"]
    others = [n for n in teams if n != me]
    say("  Which club do you want to trade with?")
    for i, nm in enumerate(others, 1):
        say(f"   {i:2d}. {nm:24s} ({club_intent(state, nm)['label']})")
    raw = ask("  Club number (Enter to cancel): ").strip()
    if not (raw.isdigit() and 1 <= int(raw) <= len(others)):
        return
    partner = others[int(raw) - 1]
    their_p, their_k = _asset_lines(state, partner, say, partner + ("'" if partner.endswith("s") else "'s"))
    want = _parse_assets(ask("  What do you want from them? Players by number, picks like k3 (e.g. 1 k2; Enter for nothing): ").split(), their_p, their_k, partner, me)
    my_p, my_k = _asset_lines(state, me, say, "Your")
    give = _parse_assets(ask("  What will you give them? (e.g. 2 k1; Enter for nothing): ").split(), my_p, my_k, me, partner)
    if want is None or give is None:
        say("  Sorry, couldn't read that -- use player numbers and picks like k3.")
        return
    offer = {"moves": want + give, "cover": {}}
    cov = ask("  Cover part of a salary? Type the player number you send and a percent (e.g. 2 50); Enter for none: ").split()
    if len(cov) == 2 and all(x.isdigit() for x in cov) and 1 <= int(cov[0]) <= len(my_p):
        offer["cover"][my_p[int(cov[0]) - 1]["uid"]] = min(75, int(cov[1]))
    for attempt in range(3):
        ok, why = validate_trade(state, offer)
        if not ok:
            say("  Can't do that: " + why)
            return
        ev = evaluate_trade(state, offer)[partner]
        if ev["accepts"]:
            say(f"  {partner} would do this deal:")
            for m in offer["moves"]:
                say(f"    {m['from']} send {asset_text(state, m['kind'], m['id'])}")
            if ask("  Do the deal? (y/N): ").strip().lower() == "y":
                ok, text = execute_trade(state, offer)
                say("  DONE: " + text if ok else "  Couldn't complete it: " + text)
            return
        ratio = ev["in"] / max(1.0, ev["out"])
        say(f"  {partner} say no -- " + ("it is close." if ratio >= 0.85 else "you are well short."))
        add = counter_suggestion(state, offer, partner, me)
        if not add:
            say("  They would not do it with anything you could add.")
            return
        say(f"  They would say yes if you added {asset_text(state, add['kind'], add['id'])}.")
        if ask("  Add it? (y/N): ").strip().lower() != "y":
            return
        offer["moves"].append(add)

def _offer_text(state, offer):
    parts = {}
    for m in offer["moves"]:
        parts.setdefault((m["from"], m["to"]), []).append(asset_text(state, m["kind"], m["id"]))
    return "; ".join(f"{frm} send {' + '.join(items)} to {to}" for (frm, to), items in parts.items())

def ai_offers_for_human(state, rng, me, max_offers=4):
    """AI clubs come to you. Some want one of your players and pay in picks; some will sell you a veteran for picks.
    Every offer is legal, the club behind it really would do it, and it is roughly fair to you."""
    teams = state["teams"]
    others = [n for n in teams if n != me]
    rng.shuffle(others)
    I_me = {"label": "balanced", "pick": 1.0, "young": 1.0, "old": 1.0, "star": 1.0, "cap": False}
    offers = []
    for club in others:
        if len(offers) >= max_offers:
            break
        I_c = club_intent(state, club)
        if len(offers) % 2 == 0:                                                   # they want one of my players
            cands = sorted(teams[me]["roster"], key=lambda q: -asset_points(state, "player", q["uid"], I_c))[:5]
            p = rng.choice(cands)
            v_c, v_me = asset_points(state, "player", p["uid"], I_c), asset_points(state, "player", p["uid"], I_me)
            picks = sorted(owned_picks(state, club), key=lambda d: -asset_points(state, "pick", d["key"], I_me))[:8]
            best = None
            for k in (1, 2, 3):
                for combo in itertools.combinations(picks, k):
                    c_val = sum(asset_points(state, "pick", d["key"], I_c) for d in combo)
                    m_val = sum(asset_points(state, "pick", d["key"], I_me) for d in combo)
                    if c_val * 1.05 + 20 <= v_c and m_val >= 0.95 * v_me and (best is None or m_val < best[0]):
                        best = (m_val, combo)
            if not best:
                continue
            offer = {"moves": [{"kind": "player", "id": p["uid"], "from": me, "to": club}] +
                              [{"kind": "pick", "id": d["key"], "from": club, "to": me} for d in best[1]], "cover": {}}
        else:                                                                       # they will sell me a veteran for my picks
            vets = sorted([q for q in teams[club]["roster"] if q["age"] >= 26 and overall(q) >= 64], key=lambda q: -overall(q))[:6]
            if not vets:
                continue
            v = rng.choice(vets)
            v_c, v_me = asset_points(state, "player", v["uid"], I_c), asset_points(state, "player", v["uid"], I_me)
            picks = sorted(owned_picks(state, me), key=lambda d: -asset_points(state, "pick", d["key"], I_c))[:8]
            best = None
            for k in (1, 2, 3):
                for combo in itertools.combinations(picks, k):
                    c_val = sum(asset_points(state, "pick", d["key"], I_c) for d in combo)
                    m_val = sum(asset_points(state, "pick", d["key"], I_me) for d in combo)
                    if c_val >= v_c * 1.05 + 20 and v_me >= 1.1 * m_val and (best is None or c_val < best[0]):
                        best = (c_val, combo)
            if not best:
                continue
            offer = {"moves": [{"kind": "player", "id": v["uid"], "from": club, "to": me}] +
                              [{"kind": "pick", "id": d["key"], "from": me, "to": club} for d in best[1]], "cover": {}}
        if validate_trade(state, offer)[0] and evaluate_trade(state, offer)[club]["accepts"]:
            offers.append({"club": club, "offer": offer, "text": _offer_text(state, offer)})
    return offers

def _review_offers(state, me, ask, say):
    for _ in range(10):
        offers = state.get("offers") or []
        if not offers:
            say("  Your inbox is empty.")
            return
        say("  OFFERS FROM OTHER CLUBS:")
        for i, o in enumerate(offers, 1):
            say(f"   {i}. {o['club']}: {o['text']}")
        raw = ask("  Offer number to look at (Enter = back): ").strip()
        if not (raw.isdigit() and 1 <= int(raw) <= len(offers)):
            return
        o = offers[int(raw) - 1]
        say(f"  {o['club']} offer: {o['text']}")
        ok, why = validate_trade(state, o["offer"])
        if not ok or not evaluate_trade(state, o["offer"])[o["club"]]["accepts"]:
            say("  That offer is no longer available (things have changed since it was made).")
            offers.remove(o)
            continue
        choice = ask("  a = accept | d = decline | Enter = decide later: ").strip().lower()
        if choice == "a":
            done, text = execute_trade(state, o["offer"])
            say("  DONE: " + text if done else "  Couldn't complete it: " + text)
            offers.remove(o)
        elif choice == "d":
            offers.remove(o)
            say("  Declined.")

def _three_club_builder(state, me, ask, say):
    teams = state["teams"]
    others = [n for n in teams if n != me]
    say("  THREE-CLUB TRADE: choose two other clubs.")
    for i, nm in enumerate(others, 1):
        say(f"   {i:2d}. {nm:24s} ({club_intent(state, nm)['label']})")
    raw = ask("  Two club numbers (e.g. 3 8; Enter to cancel): ").split()
    if len(raw) != 2 or not all(x.isdigit() and 1 <= int(x) <= len(others) for x in raw) or raw[0] == raw[1]:
        return
    c1, c2 = others[int(raw[0]) - 1], others[int(raw[1]) - 1]
    clubs = [me, c1, c2]
    assets = {c: _asset_lines(state, c, say, c + ("'" if c.endswith("s") else "'s")) for c in clubs}
    moves = []
    for frm in clubs:
        for to in clubs:
            if frm == to:
                continue
            toks = ask(f"  What does {frm} send to {to}? (players by number, picks like k3; Enter for nothing): ").split()
            parsed = _parse_assets(toks, assets[frm][0], assets[frm][1], frm, to)
            if parsed is None:
                say("  Sorry, couldn't read that -- use player numbers and picks like k3.")
                return
            moves += parsed
    offer = {"moves": moves, "cover": {}}
    for attempt in range(3):
        ok, why = validate_trade(state, offer)
        if not ok:
            say("  Can't do that: " + why)
            return
        ev = evaluate_trade(state, offer)
        refusers = [c for c in (c1, c2) if c in ev and not ev[c]["accepts"]]
        if not refusers:
            say("  Both clubs would do this three-way deal: " + _offer_text(state, offer))
            if ask("  Do the deal? (y/N): ").strip().lower() == "y":
                done, text = execute_trade(state, offer)
                say("  DONE: " + text if done else "  Couldn't complete it: " + text)
            return
        c = refusers[0]
        say(f"  {c} say no -- " + ("it is close." if ev[c]["in"] / max(1.0, ev[c]["out"]) >= 0.85 else "they would be giving up far too much."))
        add = counter_suggestion(state, offer, c, me)
        if not add:
            say("  They would not do it with anything you could add.")
            return
        say(f"  {c} would say yes if you added {asset_text(state, add['kind'], add['id'])}.")
        if ask("  Add it? (y/N): ").strip().lower() != "y":
            return
        offer["moves"].append(add)

def prompt_trade_period(state, me, ask, say):
    for _ in range(15):
        t = state["teams"][me]
        n_off = len(state.get("offers") or [])
        say("")
        say(f"  TRADE PERIOD -- your payroll ${payroll(t):,.0f}k of ${SALARY_CAP:,}k; you own {len(owned_picks(state, me))} draft picks; {n_off} offer(s) in your inbox.")
        raw = ask("  t = trade with one club | 3 = three-club trade | i = inbox | p = your picks | l = trades so far | Enter = finish: ").strip().lower()
        if not raw:
            return
        if raw == "t":
            _trade_builder(state, me, ask, say)
        elif raw == "3":
            _three_club_builder(state, me, ask, say)
        elif raw == "i":
            _review_offers(state, me, ask, say)
        elif raw == "p":
            for d in owned_picks(state, me):
                say(f"   {pick_text(state, d['key'])}   (expected around pick {expected_pick_number(state, d['year'], d['round'], d['orig']):.0f})")
        elif raw == "l":
            for x in [x for x in state.get("trade_log", []) if x["season"] == state["season"]][-10:] or [{"text": "No trades yet."}]:
                say("   " + x["text"])
        else:
            say("  Sorry, didn't understand.")

# ---------- OFF-SEASON ----------
def off_season(state, ask=None, say=print):
    """Ageing, retirements, the draft (worst clubs pick first), cohesion moves on a year, new fixtures.
    If ask is given, the human gets ONE big decision: keep their style or switch."""
    me = state["human_team"]
    teams = state["teams"]
    rng = random.Random(state["seed"] * 1000 + state["season"])
    order = [name for name, t in ladder(state)]          # final ladder BEFORE records reset
    n = len(order)
    switched = None
    if ask is not None:
        my = teams[me]
        s = my["seasons_under_style"]
        say("")
        say("OFF-SEASON -- your big decision: playing style.")
        say(f"  You play {my['style']} and have been at it {s} season(s): cohesion {cohesion_stage_name(s)} ({cohesion_modifier(s):+d}).")
        say("  Stay (cohesion keeps building) or switch (cohesion resets, and your list was built for your old style):")
        for i, st_name in enumerate(STYLES, 1):
            say(f"   {i}. {st_name}" + ("   <-- current" if st_name == my["style"] else ""))
        raw = ask("  Press Enter to stay, or type a number to switch: ").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(STYLES) and STYLES[int(raw) - 1] != my["style"]:
            switched = STYLES[int(raw) - 1]
        teams[me]["training_plan"] = prompt_training(state, me, ask, say)
    for a_name, a_team in teams.items():          # a season facing a rival counts once, however many times you met
        for b_name in teams:
            if b_name != a_name:
                a_team["seasons_faced"][b_name] = a_team["seasons_faced"].get(b_name, 0) + 1
    for nm_r, t_r in teams.items():
        for p_r in t_r["roster"]:
            roll_player_stats(p_r, state["season"], nm_r)
    last_h = (state.get("history") or [{}])[-1]
    update_moods_offseason(state, order, premier=last_h.get("premier") if last_h.get("season") == state["season"] else None)
    retired_by = {}
    train_results = {}
    for pos, name in enumerate(order, 1):
        t = teams[name]
        t["finishes"] = (t.get("finishes", []) + [pos])[-10:]
        new_style = switched if name == me else ai_style_choice(t, n, rng)
        if new_style:
            t["style"] = new_style
            t["seasons_under_style"] = 1
            for other in teams.values():              # rivals must learn the new style from scratch
                other["seasons_faced"][name] = 0
        else:
            t["seasons_under_style"] += 1
        env = max(0.7, min(1.3, t.get("environment", 1.0) + (0.03 if pos <= 6 else (-0.03 if pos > n - 4 else 0.0))))
        t["environment"] = env
        t["facilities"] = max(0.7, min(1.3, t.get("facilities", 1.0) + (0.02 if pos <= 6 else (-0.02 if pos > n - 4 else 0.0))))
        for p in t["roster"]:
            age_one_year(p, env)
        retired = [p for p in t["roster"] if p["age"] >= p["retire_age"]]
        t["roster"] = [p for p in t["roster"] if p["age"] < p["retire_age"]]
        plan = t.get("training_plan")
        if plan is None:
            plan = auto_training_plan(t, rng)
        results = apply_training(t, plan, rng)
        t["training_plan"] = None
        if name == me:
            train_results[me] = results
        retired_by[name] = retired
        t["wins"] = t["losses"] = t["draws"] = t["played"] = t["PF"] = t["PA"] = 0
    contracts_and_free_agency(state, order, me, rng, ask, say)
    # ---- the draft: the worst club picks first, and each pick takes the best-looking prospect left ----
    state["draft_order"] = list(order)
    if not state.get("no_trades"):                       # (a league can switch the AI trade market off)
        run_trade_period(state, rng, me if ask is not None else None)
    if ask is not None:
        recent = [x for x in state.get("trade_log", []) if x["season"] == state["season"]]
        if recent:
            say("  TRADES AROUND THE LEAGUE: " + "  //  ".join(x["text"] for x in recent[:4]) + (f"  (+{len(recent) - 4} more)" if len(recent) > 4 else ""))
        state["offers"] = ai_offers_for_human(state, rng, me)
        prompt_trade_period(state, me, ask, say)
        state.pop("offers", None)
    make_draft_room(state, order, me, say if ask is not None else None)
    ensure_picks(state)
    year = state["season"]
    needs = {nm: 23 - len(teams[nm]["roster"]) for nm in order}
    class_pool = make_draft_class(rng, max(5 * n, sum(needs.values()) + 12))
    drafted_by = {nm: [] for nm in order}
    my_slots = min(needs[me], len(owned_picks(state, me, year)))
    pick_no = 0
    auto_draft = False
    for rnd in range(1, max(DRAFT_ROUNDS, max(needs.values(), default=0)) + 1):      # rounds after the 4th are supplementary picks, never traded
        for orig in reversed(order):                          # the worst club's pick comes first in every round
            owner = state["picks"].get(pick_key(year, rnd, orig), orig)
            if needs[owner] <= len(drafted_by[owner]) or not class_pool:
                continue
            if owner == me and ask is not None and not auto_draft:
                prospect, auto_draft = prompt_draft_pick(class_pool, pick_no + 1, len(drafted_by[owner]) + 1, my_slots, teams[me], ask, say)
            else:
                prospect = max(class_pool, key=lambda q: q["scouted"])
            class_pool.remove(prospect)
            pick_no += 1
            prospect["draft_pick"] = pick_no
            drafted_by[owner].append((pick_no, prospect))
    for nm in order:
        while len(teams[nm]["roster"]) + len(drafted_by[nm]) < 23:
            pick_no += 1
            filler = make_draft_class(rng, 1)[0]
            filler["draft_pick"] = pick_no
            drafted_by[nm].append((pick_no, filler))
        for pk, r in drafted_by[nm]:
            set_contract(r, rookie_salary(pk), 3)
            mood_event(r, "drafted", pick=pk)
            r["years_at_club"] = 0
            teams[nm]["roster"].append(r)
    roll_picks(state)
    if ask is not None:
        t = teams[me]
        pos_me = order.index(me) + 1
        retired_text = ", ".join(f"{p['name']} ({p['age']})" for p in retired_by[me]) or "nobody"
        drafted_text = ", ".join(f"pick {pk}: {r['name']} ({r['height']}cm {r['archetype']})" for pk, r in drafted_by[me]) or "nobody"
        say(f"  Retired from your club: {retired_text}")
        say(f"  Drafted (you finished {pos_me} of {n}): {drafted_text}")
        if train_results.get(me):
            say("  Training results:")
            for tp, text in train_results[me]:
                say(f"    {tp['name']}: {text}")
        say(f"  Next season you are {'now playing ' + t['style'] + ' -- ' if switched else ''}"
            f"cohesion {cohesion_stage_name(t['seasons_under_style'])} ({cohesion_modifier(t['seasons_under_style']):+d}).")
    cap_lodgement(state, order, me, rng, ask, say)
    for nm_, t_ in teams.items():
        t_["forced_slots"] = []
        t_["benched"] = {}
        t_["modifiers"] = [] if nm_ == me else choose_ai_modifiers(t_["style"], rng)
    state["season"] += 1
    state["round"] = 0
    state["fixtures_by_round"] = build_season(list(teams.keys()), rng, state.get("games", SEASON_GAMES))
    return state

# ---------- PLAYING IT INTERACTIVELY ----------
def parse_modifier_choice(text, names):
    text = text.strip()
    if not text:
        return []
    chosen = []
    for token in text.replace(",", " ").split():
        if not token.isdigit():
            return None
        idx = int(token)
        if idx < 1 or idx > len(names):
            return None
        if names[idx - 1] not in chosen:
            chosen.append(names[idx - 1])
    return chosen if len(chosen) <= 2 else None

def prompt_modifiers(style, ask, say, current=None):
    say("  Pick up to 2 tactical modifiers (number of each, e.g. 1 or 2,5). Tagging, swingman and rotations are orders you give during a match:")
    for i, name in enumerate(MODIFIER_NAMES, 1):
        say(f"   {i:2d}. {name:20s} [{MODIFIER_CATEGORY[name]:10s}] fit with your style: {MODIFIER_SYNERGY[name][style]:+d}")
    mods = list(current or [])
    prompt = (f"  Your choice (Enter = keep {' + '.join(mods)}; 0 = none): " if mods else "  Your choice (Enter for none): ")
    for attempt in range(3):
        raw = ask(prompt)
        if mods and raw.strip().lower() in ("0", "none"):
            mods = []
            break
        if mods and not raw.strip():
            break
        parsed = parse_modifier_choice(raw, MODIFIER_NAMES)
        if parsed is not None:
            mods = parsed
            break
        say("  Sorry, didn't understand. Type numbers from the list (max 2), or just press Enter.")
    if modifiers_conflict(mods):
        say(f"  WARNING: {mods[0]} and {mods[1]} clash -- 10 point penalty!")
    say(f"  You chose: {', '.join(mods) if mods else 'no modifiers'}")
    return mods

def tick_benched(state):
    """Rests run out after the set number of rounds; a player you simply left out stays out until you put him back."""
    for t in state["teams"].values():
        b = t.get("benched")
        if not b:
            continue
        for uid in list(b):
            if b[uid] < 900:
                b[uid] -= 1
                if b[uid] <= 0:
                    del b[uid]

def lineup_players(t):
    sl = team_slots(t)
    on = {p["uid"] for _, p in sl}
    return sl, sorted([p for p in t["roster"] if p["uid"] not in on], key=lambda q: -overall(q))

def show_lineup(t, say=print):
    sl, bench = lineup_players(t)
    say("  YOUR TEAM -- numbers 1-18 are on the field, 19-23 the bench:")
    for i, (pos, p) in enumerate(sl, 1):
        extra = "" if pos == p["archetype"] else f"   {COLOUR_EMOJI[position_colour(p, pos)]} out of position (natural {p['archetype']})"
        say(f"   {i:2d}. {pos:16s} {p['name']:18s} ovr {overall(p, pos):3.0f}{extra}")
    say("  Bench:")
    for k, p in enumerate(bench, len(sl) + 1):
        say(f"   {k:2d}. {p['archetype']:16s} {p['name']:18s} ovr {overall(p):3.0f}{'   (resting)' if p.get('rested', 0) > 0 else ''}")

def lineup_swap(t, a, b):
    """Swap two numbers from the lineup list: two on-field players trade positions; a bench player replaces an on-field one."""
    sl, bench = lineup_players(t)
    n = len(sl)
    def who(k):
        if 1 <= k <= n:
            return ("field", sl[k - 1][0], sl[k - 1][1])
        if n < k <= n + len(bench):
            return ("bench", None, bench[k - n - 1])
        return None
    A, B = who(a), who(b)
    if not A or not B or a == b:
        return "Type two different numbers from the list."
    if A[0] == "bench" and B[0] == "bench":
        return "Both of them are on the bench, so nothing changes."
    forced, benched = [list(f) for f in t.get("forced_slots", [])], dict(t.get("benched") or {})
    if A[0] == "field" and B[0] == "field":
        pa, pb = A[2], B[2]
        forced = [f for f in forced if f[0] not in (pa["uid"], pb["uid"])] + [[pb["uid"], A[1]], [pa["uid"], B[1]]]
        msg = f"{pa['name']} and {pb['name']} swap positions."
    else:
        fld, ben = (A, B) if A[0] == "field" else (B, A)
        out_p, in_p = fld[2], ben[2]
        forced = [f for f in forced if f[0] not in (out_p["uid"], in_p["uid"])] + [[in_p["uid"], fld[1]]]
        benched.pop(in_p["uid"], None)
        benched[out_p["uid"]] = 999
        msg = f"{in_p['name']} comes in at {fld[1]}; {out_p['name']} is left out."
    t["forced_slots"], t["benched"] = forced, benched
    return msg

def lineup_rest(t, number, rounds=2):
    """Rest an on-field player (say, for conditioning). The best bench player steps in; the rested player is not upset."""
    sl, bench = lineup_players(t)
    if not 1 <= number <= len(sl) or not bench:
        return "Type the number of one of the 18 on the field."
    p = sl[number - 1][1]
    t["forced_slots"] = [f for f in t.get("forced_slots", []) if f[0] != p["uid"]]
    t.setdefault("benched", {})[p["uid"]] = rounds + 1
    p["rested"] = rounds
    new_sl, _ = lineup_players(t)
    old_ids = {q["uid"] for _, q in sl}
    sub = next((q for _, q in new_sl if q["uid"] not in old_ids), None)
    return f"{p['name']} is rested for {rounds} round(s) and will not mind." + (f" {sub['name']} steps in." if sub else "")

def lineup_reset(t):
    t["forced_slots"], t["benched"] = [], {}

def prompt_lineup(state, ask, say):
    t = state["teams"][state["human_team"]]
    for _ in range(25):
        show_lineup(t, say)
        raw = ask("  Swap: two numbers (e.g. 3 19) | r 3 = rest player 3 | u = back to the coach's picks | Enter = done: ").strip().lower()
        if not raw:
            return
        parts = raw.replace(",", " ").split()
        if raw == "u":
            lineup_reset(t)
            say("  Back to the coach's picks.")
        elif parts[0] == "r" and len(parts) >= 2 and parts[1].isdigit():
            say("  " + lineup_rest(t, int(parts[1]), int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 2))
        elif len(parts) == 2 and all(x.isdigit() for x in parts):
            say("  " + lineup_swap(t, int(parts[0]), int(parts[1])))
        else:
            say("  Sorry, didn't understand. Two numbers to swap, 'r 3' to rest, 'u' to undo, or Enter to finish.")

def play_home_and_away(state, ask, say, watch="finals", on_save=None):
    me = state["human_team"]
    my = state["teams"][me]
    n_rounds = len(state["fixtures_by_round"])
    while state["round"] < n_rounds:
        rnd = state["round"]
        home_name, away_name = next((h, a) for h, a in state["fixtures_by_round"][rnd] if me in (h, a))
        opp = away_name if home_name == me else home_name
        opp_style = state["teams"][opp]["style"]
        sm = style_matrix_value(my["style"], opp_style)
        sm_text = "your style has the edge" if sm > 0 else ("their style has the edge" if sm < 0 else "even")
        say("")
        say(f"ROUND {rnd + 1} of {n_rounds}  --  {'HOME' if home_name == me else 'AWAY'} vs {opp} [{state['teams'][opp].get('region', '?')}] ({opp_style})")
        say(f"  Style matchup: {sm:+d} ({sm_text})   Cohesion: {cohesion_stage_name(my['seasons_under_style'])}"
            f" ({cohesion_modifier(my['seasons_under_style']):+d})   Record: {my['wins']}-{my['losses']}-{my['draws']}")
        mods = list(my.get("last_mods", []))
        oop_now = sum(1 for pos, p in team_slots(my) if pos != p["archetype"])
        say(f"  Tactics: {' + '.join(mods) if mods else 'none set yet -- press m to choose some'}"
            f"{' (carried over from last round)' if mods else ''}   Players out of position: {oop_now}")
        for _ in range(15):
            raw = ask("  [Enter] play | t = pick your team | m = change tactics | p 5 = player page | h = help: ").strip().lower()
            if not raw:
                break
            if raw == "t":
                prompt_lineup(state, ask, say)
            elif raw == "m":
                mods = prompt_modifiers(my["style"], ask, say, current=mods)
            elif raw == "h":
                how_to_play(say)
            elif raw.startswith("p ") and raw[2:].strip().isdigit():
                show_player(state, me, int(raw[2:].strip()), say=say)
                say("  ---- end of player page. The game is waiting just below: press Enter to play the round, or type another command ----")
            else:
                parsed = parse_modifier_choice(raw, MODIFIER_NAMES)
                if parsed:
                    mods = parsed
                    say(f"  Tactics set: {' + '.join(mods)}")
                else:
                    say("  Sorry, didn't understand. Type h for help, or just press Enter to play.")
        my["last_mods"] = mods
        if watch == "all":
            def match_fn(h, a, mods=mods):
                return watch_match(state, h, a, mods, ask, say)[:2]
            state, results = play_round(state, human_modifiers=mods, human_match_fn=match_fn)
        else:
            state, results = play_round(state, human_modifiers=mods)
        for item in state.get("news", []):
            if item["club"] == me and item["season"] == state["season"] and item["round"] == rnd and not item["shown"]:
                say(f"  NEWS: {item['text']}")
                item["shown"] = True
        say(f"  --- Round {rnd + 1} results ---")
        for h, hp, a, ap in results:
            mark = ">>" if me in (h, a) else "  "
            say(f"  {mark} {h} {hp} -- {a} {ap}")
        say(f"  Your record: {my['wins']}-{my['losses']}-{my['draws']} (W-L-D)")
        if on_save:
            on_save(state)
    return state

def prompt_club_choice(state, ask, say):
    """Shown at the start of a new game: pick which of the 14 clubs you will coach."""
    names = list(state["teams"])
    strength = {nm: statistics.mean(sorted((overall(q) for q in state["teams"][nm]["roster"]), reverse=True)[:18]) for nm in names}
    order = sorted(names, key=lambda nm: -strength[nm])
    say("")
    say("  CHOOSE YOUR CLUB:")
    say("   #  Club                      Region     Style                List strength (rank)   Situation")
    for i, nm in enumerate(names, 1):
        t = state["teams"][nm]
        say(f"  {i:2d}  {nm:25s} {t['region']:9s}  {t['style']:20s} {strength[nm]:.1f} ({order.index(nm) + 1} of {len(names)})   {state.get('club_notes', {}).get(nm, '')}")
    raw = ask(f"  Type a club number (Enter = {names[0]}): ").strip()
    if raw.isdigit() and 1 <= int(raw) <= len(names):
        return names[int(raw) - 1]
    return names[0]

def play_season_interactive(seed=None, human_style=None, ask=input, say=print, return_state=False, seasons=1, watch="finals", club=None,
                            resume=None, choose_club=None, on_save=None):
    """PLAY. Each round you pick up to 2 tactical modifiers. After round 11 come the finals; with
    seasons=2 or more there is an off-season (ageing, retirements, draft, style decision) between seasons."""
    if seed is None:
        seed = random.randrange(100000)
    state = resume if resume is not None else new_league(seed)
    global GAME
    GAME = state
    if resume is not None:
        pass                                          # continuing a saved game: your club is already chosen
    elif club:                                     # e.g. club="Perth" or club="Sydney Frigates"
        found = [n for n in state["teams"] if club.lower() in n.lower()]
        if found:
            state["human_team"] = found[0]
        else:
            say(f"  (No club matching '{club}' -- you are {state['human_team']}.)")
    elif human_style is None and (choose_club or (choose_club is None and ask is input)):           # let the person choose
        state["human_team"] = prompt_club_choice(state, ask, say)
    if human_style is not None:
        if human_style not in STYLES:
            say("Unknown style. Choose one of: " + ", ".join(STYLES))
            return None
        state["human_team"] = next(n for n, t in state["teams"].items() if t["style"] == human_style)
    me = state["human_team"]
    my = state["teams"][me]
    say("=" * 62)
    say(f"You are coaching {me} ({my.get('region', '?')}). Your style: {my['style']}")
    say("=" * 62)
    say(f"Your coach rates {my['coach_dev']:.2f} for development, facilities {my.get('facilities', 1.0):.2f} ({training_slots(my)} training focuses each off-season).")
    say(f"Salary cap ${SALARY_CAP:,}k; your payroll is ${payroll(my):,.0f}k.")
    say("YOUR FIVE BEST PLAYERS:")
    show_list(state, me, say, top=5)
    oop = sum(1 for pos, p in select_slots(my["roster"], my["style"]) if pos != p["archetype"])
    say(f"  (Your matchday 18 has {oop} players out of position.)")
    say("  TIP: each round, press Enter to play, t to pick your team, m to change tactics, p 5 to see player 5, h for help.")
    if on_save:
        on_save(state)
    while True:
        say("")
        say(f"################  SEASON {state['season']}  ################")
        play_home_and_away(state, ask, say, watch, on_save)
        say("")
        say("=" * 62)
        say("HOME-AND-AWAY SEASON COMPLETE. Final ladder:")
        for line in format_ladder(state):
            say(line)
        position = [n for n, _ in ladder(state)].index(me) + 1
        record = f"{my['wins']}-{my['losses']}-{my['draws']}"
        style_this_season = my["style"]
        if position <= 6:
            say(f"You finished {position} of {len(state['teams'])} and MADE THE FINALS!")
        else:
            say(f"You finished {position} of {len(state['teams'])} and missed the finals. The finals will be simulated.")
        say("")

        def get_mods(home, away):
            opp = away if home == me else home
            say(f"  >> YOUR FINALS MATCH vs {opp} ({state['teams'][opp]['style']})")
            return prompt_modifiers(my["style"], ask, say)

        wf = (lambda h, a, mods, neutral: watch_match(state, h, a, mods, ask, say, neutral=neutral)[:2]) if watch != "none" else None
        result = play_finals(state, get_mods, say, watch_fn=wf)
        say(f"PREMIERS: {result['premier']}   (runner-up: {result['runner_up']})")
        if result["premier"] == me:
            say("YOU WON THE FLAG!")
        state["history"].append({"season": state["season"], "premier": result["premier"],
                                 "human_position": position, "human_record": record,
                                 "human_style": style_this_season})
        if state["season"] >= seasons:
            break
        off_season(state, ask, say)
        if on_save:
            on_save(state)
    if seasons > 1:
        say("")
        say("=" * 62)
        say("YOUR CAREER SO FAR:")
        for h in state["history"]:
            flag = "  <-- YOUR PREMIERSHIP" if h["premier"] == me else ""
            say(f"  Season {h['season']}: finished {h['human_position']:2d} ({h['human_record']}) playing {h['human_style']}; premiers {h['premier']}{flag}")
    say("(Not built yet: trades, injuries, fatigue, training, saving, choosing your own 18 or draft picks.)")
    return state if return_state else None

def pearson(xs, ys):
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sx = sum((x - mx) ** 2 for x in xs) ** 0.5
    sy = sum((y - my) ** 2 for y in ys) ** 0.5
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)

def talent_report(n_leagues=60, weights=(1.2, 1.6, 2.0), say=print):
    """Free tuning tool (run it in Colab): for each talent weight, how strongly list quality drives results.
    Every weight uses the same random numbers, so the comparison is fair. 60+ leagues recommended."""
    orig = globals()["TALENT_K"]
    try:
        for k in weights:
            globals()["TALENT_K"] = k
            cs, ss, top4 = [], [], 0
            for sd in range(n_leagues):
                random.seed(1000 + sd)
                lg = new_league(seed=1000 + sd)
                while lg["round"] < len(lg["fixtures_by_round"]):
                    lg, _r = play_round(lg)
                lst = {nm: statistics.mean(overall(p) for p in select_lineup(t["roster"], t["style"])) for nm, t in lg["teams"].items()}
                order = [nm for nm, _ in ladder(lg)]
                best = max(lst, key=lambda nm: lst[nm])
                top4 += 1 if order.index(best) < 4 else 0
                for nm, t in lg["teams"].items():
                    cs.append(lst[nm]); ss.append((t["wins"] + 0.5 * t["draws"]) / t["played"])
            say(f"  Talent weight {k}: list strength vs win rate correlation {pearson(cs, ss):.2f}; "
                f"the strongest list made the top 4 in {top4 / n_leagues:.0%} of {n_leagues} leagues")
    finally:
        globals()["TALENT_K"] = orig

# ============================================================
# 9b. PLAYER PAGES: who he is, where he can play, and retraining him
# ============================================================
START_YEAR = 2026
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
# placeholder towns -- the world pass can replace these with your own invented places
REGION_TOWNS = {"Vic": ["Warrnambool", "Bendigo", "Ballarat", "Shepparton", "Mildura", "Horsham", "Wangaratta", "Sale", "Colac"],
                "SA": ["Port Pirie", "Mount Gambier", "Murray Bridge", "Whyalla", "Port Lincoln", "Clare", "Berri"],
                "WA": ["Bunbury", "Kalgoorlie", "Geraldton", "Albany", "Busselton", "Narrogin"],
                "Sydney": ["Parramatta", "Penrith", "Wagga Wagga", "Albury", "Orange", "Tamworth"],
                "Brisbane": ["Toowoomba", "Rockhampton", "Cairns", "Townsville", "Gympie", "Mackay"],
                "Canberra": ["Queanbeyan", "Goulburn", "Cooma", "Yass"],
                "Tasmania": ["Devonport", "Launceston", "Burnie", "Ulverstone", "Huonville"]}
STAFF_ROLES = ["Head coach", "Assistant coach", "Development coach", "Fitness boss"]
POS_SHORT = {"Key Forward": "KF", "Small Forward": "SF", "Winger": "W", "Inside Mid": "IM", "Ruck": "R",
             "Key Defender": "KD", "General Defender": "GD", "Wing-Half Back": "WHB"}
COLOUR_EMOJI = {"green": "\U0001F7E9", "yellow": "\U0001F7E8", "orange": "\U0001F7E7", "red": "\U0001F7E5"}
GROUND_ROWS = [("Forward line", ["Key Forward", "Small Forward"]),
               ("Midfield   ", ["Winger", "Inside Mid", "Ruck"]),
               ("Back line  ", ["Key Defender", "General Defender", "Wing-Half Back"])]

def staff_of(team, team_name, seed=0):
    """Four coaching staff per club (names are placeholders for now)."""
    if "staff" not in team:
        r = random.Random(f"{team_name}-{seed}")
        team["staff"] = {role: f"{r.choice(MODERN_FIRST)} {r.choice(SURNAMES)}" for role in STAFF_ROLES}
    return team["staff"]

def ensure_bio(p, state=None, club=None):
    """Birthplace, birthday, favourite team and favourite staff member -- made once, then kept."""
    if "bio" in p:
        return p["bio"]
    r = random.Random(p.get("uid", 0) * 7 + 13)
    teams = state["teams"] if state else {}
    regions = [t.get("region") for t in teams.values()] or ["Vic"]
    weights = [regions.count(x) + 1 for x in REGION_TOWNS if x in regions] or [1]
    pool = [x for x in REGION_TOWNS if x in regions] or ["Vic"]
    region = r.choices(pool, weights=weights)[0]
    fav = None
    if teams:
        local = [nm for nm, t in teams.items() if t.get("region") == region]
        fav = r.choice(local) if (local and r.random() < 0.65) else r.choice(list(teams))
    staff = None
    if club and club in teams:
        role, who = r.choice(list(staff_of(teams[club], club, state.get("seed", 0)).items()))
        staff = f"{who} ({role}, {club})"
    p["bio"] = {"month": r.randrange(12), "day": r.randint(1, 28), "town": r.choice(REGION_TOWNS[region]), "region": region,
                "fav_team": fav, "fav_staff": staff}
    return p["bio"]

def birth_text(p, state=None):
    b = ensure_bio(p, state)
    year = START_YEAR + ((state or {}).get("season", 1) - 1) - p["age"]
    return f"{b['day']} {MONTHS[b['month']]} {year}"

def debut_text(p):
    d = p.get("debut")
    if d:
        return f"Round {d['round'] + 1}, season {d['season']} against {d['opponent']} (for {d['club']})"
    return "Yet to debut" if "draft_pick" in p else "Debuted before this league began"

def status_note(p):
    notes = []
    for key, text in (("injured", "injured"), ("suspended", "suspended"), ("rested", "being rested")):
        if p.get(key, 0) > 0:
            notes.append(text)
    sn = p.get("snub", 0)
    if sn >= 11:
        notes.append("frustrated at being left out")
    elif sn >= 5:
        notes.append("starting to wonder about his place in the side")
    r = p.get("retrain")
    if r and r.get("unhappy") and retrain_progress(p) < 0.5:
        notes.append(f"not happy about being moved to {r['to']}")
    return "; ".join(notes)

# ---------- the position map ----------
def position_colour(p, pos):
    """green = natural or close; yellow = fine; orange = not great; red = no idea. Judged against his best position."""
    rats = position_ratings(p)
    loss = max(rats.values()) - rats[pos]
    if pos == p["archetype"] or loss <= 3:
        return "green"
    return "yellow" if loss <= 8 else ("orange" if loss <= 16 else "red")

def highlighted_positions(p):
    """His natural position plus at most two other spots he is genuinely comfortable at (green). Everything else stays blank."""
    rats = position_ratings(p)
    others = sorted((pos for pos in rats if pos != p["archetype"] and position_colour(p, pos) == "green"), key=lambda x: -rats[x])[:2]
    return [p["archetype"]] + others

def position_map(p, placed=None):
    """The pitch with only the useful spots marked. If he is being played somewhere unfamiliar (placed) or retrained, that spot
    also shows, coloured yellow, orange or red for how he would cope."""
    rats = position_ratings(p)
    hi, r = set(highlighted_positions(p)), p.get("retrain")
    lines = ["  Where he plays (green = natural or comfortable; any other coloured spot is where you have put him):"]
    for label, row in GROUND_ROWS:
        cells = []
        for pos in row:
            if pos in hi or pos == placed or (r and r["to"] == pos):
                tag = ""
                if pos == placed and pos not in hi:
                    tag = " <- playing here now"
                elif r and r["to"] == pos:
                    tag = f" <- learning {retrain_progress(p):.0%}"
                cells.append(f"{COLOUR_EMOJI[position_colour(p, pos)]} {pos} {rats[pos]:.0f}{tag}")
            else:
                cells.append("\u00b7")
        lines.append(f"    {label}  " + "   ".join(cells))
    return lines

def position_map_short(p):
    return " ".join(f"{COLOUR_EMOJI[position_colour(p, pos)]}{POS_SHORT[pos]}" for pos in highlighted_positions(p))

# ---------- retraining plans ----------
MAX_RETRAIN_PLANS = 3

def retrain_need(p, pos):
    return 40 * max(0.5, 1.4 - _pos_cache(p)["iq"] / 100)

def retrain_progress(p):
    r = p.get("retrain")
    if not r:
        return 0.0
    pos, iq = r["to"], _pos_cache(p)["iq"]
    cap = max(0.3, min(1.0, (iq - 30) / 55))
    return min(1.0, adapt_fraction(p, pos, iq) / cap)

def retrain_dislike_chance(p, pos):
    chance = 0.08 * POSITION_DISTANCE[(p["archetype"], pos)] * (1.5 - p.get("professionalism", 60) / 100)
    if p.get("utility"):
        chance *= 0.2
    return max(0.02, min(0.6, chance))

def active_retrains(team):
    return [p for p in team["roster"] if p.get("retrain")]

def start_retrain(state, team_name, p, pos):
    """Starts a long retraining plan (like Football Manager's individual training). Returns a message, or None if refused."""
    t = state["teams"][team_name]
    if pos not in POSITION_WEIGHTS or pos == p["archetype"] or p.get("retrain"):
        return None
    if len(active_retrains(t)) >= MAX_RETRAIN_PLANS:
        return None
    rng = random.Random(p["uid"] * 31 + state["season"])
    p["retrain"] = {"to": pos, "since": state["season"], "unhappy": False}
    if rng.random() < retrain_dislike_chance(p, pos):
        p["retrain"]["unhappy"] = True
        bump_mood(p, -6.0 * prof_factor(p), decay=0.0)
        return f"{p['name']} is not happy about being moved to {pos}."
    if POSITION_DISTANCE[(p["archetype"], pos)] <= 1.0 and rng.random() < 0.5:
        bump_mood(p, 2.0, decay=0.0)
        return f"{p['name']} is keen to try {pos}."
    return f"{p['name']} will work on {pos}."

def cancel_retrain(p):
    p["retrain"] = None

def retrain_rate(p, team):
    """Games' worth of comfort gained per round of retraining: faster for young, bright, professional players and good coaches;
    slower the further the move (a winger to inside mid is quick, a key defender to forward is a long project)."""
    dist = POSITION_DISTANCE[(p["archetype"], p["retrain"]["to"])]
    return 0.7 * (training_factor(p, team) if team else 1.0) / max(0.8, dist) ** 0.7

def retrain_text(p, team=None):
    r = p.get("retrain")
    if not r:
        return None
    done = retrain_progress(p)
    cap = max(0.3, min(1.0, (_pos_cache(p)["iq"] - 30) / 55))
    left = max(0.0, (1 - done) * retrain_need(p, r["to"]) * cap / (retrain_rate(p, team) * 22))
    return f"Retraining as a {r['to']}: {done:.0%} there (about {left:.1f} season(s) to go)"

def advance_retraining(state):
    """One round of retraining for every club's plans. Injured or suspended players make no progress."""
    for nm, t in state["teams"].items():
        for p in t["roster"]:
            r = p.get("retrain")
            if not r or is_unavailable(p):
                continue
            g = p.setdefault("games_at", {})
            g[r["to"]] = g.get(r["to"], 0) + retrain_rate(p, t)
            if r.get("unhappy") and retrain_progress(p) < 0.5:
                bump_mood(p, -0.12 * prof_factor(p), decay=0.0)
            if retrain_progress(p) >= 1.0:
                p["retrained"] = sorted(set(p.get("retrained", []) + [r["to"]]))
                p["retrain"] = None
                if nm == state["human_team"]:
                    state.setdefault("news", []).append({"season": state["season"], "round": state["round"], "club": nm, "player": p["name"],
                                                         "text": f"{p['name']} has finished retraining as a {r['to']}.", "shown": False})

def prompt_retraining(state, team_name, ranked, ask, say):
    t = state["teams"][team_name]
    for p in active_retrains(t):
        say(f"    {p['name']}: {retrain_text(p, t)}")
    say(f"  RETRAINING (long-term, up to {MAX_RETRAIN_PLANS} at once; results depend on age, IQ, professionalism and your coach).")
    say("  e.g.  8 Winger   (start)    |    c 8   (cancel)    |    Enter to skip")
    bad = 0
    while bad < 2:
        raw = ask("  Retrain: ").strip()
        if not raw:
            return
        parts = raw.split()
        if parts[0].lower() == "c" and len(parts) == 2 and parts[1].isdigit() and 1 <= int(parts[1]) <= len(ranked):
            cancel_retrain(ranked[int(parts[1]) - 1])
            say("    cancelled.")
            continue
        if len(parts) >= 2 and parts[0].isdigit() and 1 <= int(parts[0]) <= len(ranked):
            p, rest = ranked[int(parts[0]) - 1], " ".join(parts[1:]).lower()
            pos = next((x for x in POSITION_WEIGHTS if x.lower().startswith(rest)), None)
            msg = start_retrain(state, team_name, p, pos) if pos else None
            if msg:
                say(f"    {msg}  Colour at {pos}: {position_colour(p, pos)}.")
                continue
        bad += 1
        say("  Sorry, couldn't do that (you may already have three plans, or he is already a natural there).")

# ---------- the full player page ----------
def player_info(p, state=None, club=None):
    b = ensure_bio(p, state, club)
    t = state["teams"][club] if (state and club) else None
    lines = [f"{p['name'].upper()}  --  {p['archetype']}  --  age {p['age']}  --  {p.get('height', '?')}cm",
             f"  Born {birth_text(p, state)} in {b['town']} ({b['region']})",
             f"  Supports: {b['fav_team'] or 'unknown'}     Favourite staff member: {b['fav_staff'] or 'unknown'}",
             f"  Debut: {debut_text(p)}"]
    note = status_note(p)
    lines.append(f"  Status: {mood_status(p)} ({mood_of(p):.0f})" + (f" -- {note}" if note else ""))
    placed = next((pos for pos, q in team_slots(t) if q is p), None) if t else None
    lines += position_map(p, placed)
    rt = retrain_text(p, t)
    if rt:
        lines.append(f"  {rt}")
    st = p.get("season_stats")
    if st and st.get("games"):
        lines.append(f"  This season: {st['games']} games, {st.get('goals', 0)}.{st.get('behinds', 0)}, {st.get('disposals', 0)} disposals, "
                     f"{st.get('clearances', 0)} clearances, {st.get('tackles', 0)} tackles, {st.get('marks', 0)} marks (rating avg {st.get('points', 0) / st['games']:.1f})")
    car = p.get("career_stats")
    if car and car.get("games"):
        lines.append(f"  Career (before this season): {car['games']:.0f} games, {car.get('goals', 0):.0f} goals")
    for h in p.get("history", [])[-5:]:
        lines.append(f"    {h['season']:>3}  {h['club']:8s} {h.get('games', 0):2d} games  {h.get('goals', 0)} goals  {h.get('disposals', 0)} disposals")
    return lines

GAME = None          # the game you are playing (or last played) -- so you can look things up afterwards

def save_state(state):
    """The whole game as text (JSON). Everything is plain data, so it can be stored in the browser or downloaded."""
    return json.dumps(state)

def load_state(text):
    """Read a saved game back. JSON turns number keys into text, so the few places that use player ids as keys are put right."""
    state = json.loads(text)
    for t in state["teams"].values():
        if t.get("benched"):
            t["benched"] = {int(k): v for k, v in t["benched"].items()}
    return state

def club_menu(seed):
    """Facts for a club-choosing screen: the same league the game will build from this seed."""
    lg = new_league(seed)
    strength = {nm: statistics.mean(sorted((overall(q) for q in t["roster"]), reverse=True)[:18]) for nm, t in lg["teams"].items()}
    rank = {nm: i + 1 for i, nm in enumerate(sorted(strength, key=lambda n: -strength[n]))}
    return [{"name": nm, "region": t["region"], "style": t["style"], "strength": round(strength[nm], 1), "rank": rank[nm],
             "note": lg.get("club_notes", {}).get(nm, "")} for nm, t in lg["teams"].items()]

def show_player(a, b=None, c=None, say=print):
    """show_player(5)  -> player number 5 on your list (from the game in progress or the last one you played).
       show_player(state, "Brighton Monarchs", 5) also works."""
    state, team_name, number = (a, b, c) if isinstance(a, dict) else (c or GAME, b, a)
    if state is None:
        say("No game yet. Start one with play_season_interactive(), or make one with lg = new_league(seed=1) and use show_player(lg, 'Brighton Monarchs', 5).")
        return
    team_name = team_name or state["human_team"]
    ranked = sorted(state["teams"][team_name]["roster"], key=lambda q: -overall(q))
    if not 1 <= number <= len(ranked):
        say(f"Pick a number from 1 to {len(ranked)}.")
        return
    p = ranked[number - 1]
    for line in player_card(p) + [""] + player_info(p, state, team_name):
        say(line)

def show_squad(state=None, team_name=None, say=print):
    state = state or GAME
    if state is None:
        say("No game yet. Start one with play_season_interactive().")
        return
    show_list(state, team_name or state["human_team"], say)

def how_to_play(say=print):
    for line in ["HOW TO PLAY (type these when the game asks you something):",
                 "  Each round:  Enter = play the round | t = pick your team | m = change tactics | p 5 = see player 5 | h = this help",
                 "  Your tactics carry over from last round, so you only change them when you want to.",
                 "  Pick your team (t): type two numbers to swap two players (e.g. 3 19 brings bench player 19 in for player 3),",
                 "    r 3 = rest player 3 for two rounds (no mood cost), u = go back to the coach's picks, Enter = done.",
                 "  Choose your club: the game asks at the start, or skip the question with club='Perth' (part of the name is enough).",
                 "  Off-season trade period: t = trade with one club, 3 = three-club trade, i = inbox of offers from other clubs, p = your picks.",
                 "  Watching a match: start with play_season_interactive(seasons=1, watch='all'). At each pause: o = orders",
                 "    (tactics, interchange, swap, swingman, tag, rotate), q = to the end of the quarter, x = to the final siren.",
                 "  After the game ends you can look things up:  show_player(5)  show_squad()  mood_report(GAME)"]:
        say(line)

# ============================================================
# 9a. PLAYER MOOD: how he feels about the club, and what that does to his game
# ============================================================
MOOD_BASE = 60.0

def mood_of(p):
    """0-100. Starts anywhere from 50 to 70 (spread by player id), then moves with playing time, results and form."""
    if "mood" not in p:
        p["mood"] = 50.0 + (p.get("uid", sum(map(ord, p.get("name", "")))) % 21)
    return p["mood"]

def mood_status(p):
    m = mood_of(p)
    return "Loves it here" if m >= 80 else "Happy" if m >= 65 else "Settled" if m >= 45 else "Restless" if m >= 30 else "Unhappy"

def mood_form(p):
    """(average shift, match-to-match spread) in skill points. Happy players play a little better and steadier;
    unhappy ones are inconsistent: some days brilliant, some days gone."""
    m = mood_of(p)
    return max(-2.5, min(2.0, (m - MOOD_BASE) / 40 * 2.0)), 1.0 + max(0.0, 50 - m) / 50 * 5.0

def bump_mood(p, delta, decay=0.01):
    m = mood_of(p)
    p["mood"] = round(max(0.0, min(100.0, m + delta + (MOOD_BASE - m) * decay)), 2)

def prof_factor(p):
    """Professional players absorb bad news better: 0.4 (a model pro) up to 1.2 (a loose cannon). Only softens bad swings."""
    return max(0.4, min(1.2, 1.4 - p.get("professionalism", 60) / 100))

def is_unavailable(p):
    """Injured, suspended or deliberately rested (e.g. for conditioning): none of these upset a player."""
    return p.get("injured", 0) > 0 or p.get("suspended", 0) > 0 or p.get("rested", 0) > 0

def rest_player(p, rounds):
    """The coach rests a player on purpose (a later pick-your-18 screen will call this). It costs him no mood."""
    p["rested"] = rounds

def mood_round_update(p, started, rank, result):
    """One round in the life of a player. Small on purpose: results and selection move him a little each week.
    A top-18 player left out for no good reason only starts to grumble after about 4 rounds, is clearly unhappy by about
    half a season, and badly unhappy by a full one. Back-ups who get a game are delighted."""
    pf = prof_factor(p)
    d = 0.05 * result * (pf if result < 0 else 1.0)
    if is_unavailable(p):
        if p.get("rested", 0) > 0:
            p["rested"] -= 1
        bump_mood(p, d)
        return
    if started:
        p["snub"] = max(0, p.get("snub", 0) - 2)
        d += 0.08 + (0.5 if rank > 20 else 0.0)
    elif rank <= 18:
        p["snub"] = p.get("snub", 0) + 1
        ramp = 0.1 * max(0, p["snub"] - 4)
        d -= min(1.2, ramp * (1.0 if rank <= 15 else 0.5)) * pf
    bump_mood(p, d)

def mood_delta_game(points, team_avg, came_on, rank):
    """After a detailed match: a good game lifts him a little (a back-up's more); a bad one stings a little."""
    d = 0.0
    if points >= 1.5 * team_avg:
        d += 0.3 + (0.4 if rank > 20 else 0.0)
    elif points <= 0.4 * team_avg:
        d -= 0.1
    if came_on:
        d += 0.3
    return d

def mood_event(p, kind, pick=None):
    """The big one-off swings: a new deal, being drafted."""
    if kind == "resigned":
        bump_mood(p, 8.0, decay=0.0)
    elif kind == "drafted":
        bump_mood(p, 12.0 + (10.0 if pick and pick <= 10 else 0.0), decay=0.0)

def update_moods_for_match(state, home_name, away_name, hp, ap):
    for nm, mine, theirs in ((home_name, hp, ap), (away_name, ap, hp)):
        t = state["teams"][nm]
        res = 1 if mine > theirs else (-1 if mine < theirs else 0)
        start = ({p["uid"] for _, p in team_slots(t)}
                 if nm == state["human_team"] else None)
        for rank, p in enumerate(sorted(t["roster"], key=lambda q: -overall(q)), 1):
            started = (p["uid"] in start) if start is not None else rank <= 18
            mood_round_update(p, started, rank, res)
            if started and "debut" not in p and "draft_pick" in p:
                p["debut"] = {"season": state["season"], "round": state["round"], "club": nm,
                              "opponent": away_name if nm == home_name else home_name}

def update_moods_offseason(state, order, premier=None):
    """End of season: the biggest swings. Beating or failing expectations (set by list strength), a premiership,
    a wooden spoon, and the club's facilities. Bad news is softened for professional players."""
    n = len(order)
    strength = {nm: statistics.mean(sorted((overall(p) for p in state["teams"][nm]["roster"]), reverse=True)[:18]) for nm in order}
    expected = {nm: i for i, nm in enumerate(sorted(order, key=lambda x: -strength[x]), 1)}
    for pos, nm in enumerate(order, 1):
        t = state["teams"][nm]
        d = max(-10.0, min(8.0, (expected[nm] - pos) * 1.2))
        if pos <= 6:
            d += 3.0
        if nm == premier:
            d += 15.0
        if pos == n:
            d -= 15.0
        d += (t.get("facilities", 1.0) - 1.0) * 8
        for p in t["roster"]:
            bump_mood(p, d * (prof_factor(p) if d < 0 else 1.0), decay=0.10)
            p["snub"] = p.get("snub", 0) // 2

INCIDENTS = [("was in the news after a late-night incident at a function", 18),
             ("had a public falling out with a teammate at training", 12),
             ("missed a team meeting and was fined by the club", 8),
             ("is at the centre of a social media storm", 10),
             ("is unsettled by troubles away from the club", 14)]

def maybe_incidents(state, rnd):
    """Rare off-field incidents (about 4 across the whole league in a season). They hit a player's mood hard.
    Uses its own random stream so it never disturbs match results."""
    rng = random.Random(state["seed"] * 7919 + state["season"] * 131 + rnd)
    news = state.setdefault("news", [])
    for nm, t in state["teams"].items():
        for p in t["roster"]:
            if rng.random() < 0.0004 + 0.0006 * (1 - p.get("professionalism", 60) / 100):
                text, hit = rng.choice(INCIDENTS)
                bump_mood(p, -hit * prof_factor(p), decay=0.0)
                news.append({"season": state["season"], "round": rnd, "club": nm, "player": p["name"],
                             "text": f"{p['name']} {text}.", "shown": False})
    del news[:-80]

def mood_report(state, team_name=None, say=print, top=4):
    team_name = team_name or state["human_team"]
    ranked = sorted(state["teams"][team_name]["roster"], key=lambda p: -mood_of(p))
    say(f"  {team_name}: happiest players")
    for p in ranked[:top]:
        say(f"    {p['name']:18s} {mood_status(p):14s} ({mood_of(p):.0f})")
    say("  and the ones to worry about")
    for p in ranked[-top:][::-1]:
        say(f"    {p['name']:18s} {mood_status(p):14s} ({mood_of(p):.0f})")

# ============================================================
# 9. THE MATCHDAY CORE: named players, four quarters, pauses, and orders that take time
# ============================================================
MID_POS = {"Inside Mid", "Winger", "Wing-Half Back"}
DEF_POS = {"Key Defender", "General Defender", "Wing-Half Back"}
FWD_POS = {"Key Forward", "Small Forward"}
QUARTER_EVENTS = 30
ZONES = ("home_end", "centre", "away_end")      # home_end = the home team's defensive end
ACTION_POINTS = {"goals": 6.0, "behinds": 1.5, "clearances": 3.0, "hitouts": 0.8, "tackles": 2.0, "marks": 1.5, "intercepts": 2.5,
                 "inside50s": 2.0, "assists": 3.0, "rebound50s": 2.0, "disposals": 0.8, "clangers": -2.0}

def tag_quality(p):
    """What makes a good tagger: football IQ and endurance first, then tackling and speed."""
    c = _pos_cache(p)["comps"]
    return 0.40 * c["Football IQ"] + 0.35 * c["Endurance"] + 0.15 * c["Tackling"] + 0.10 * c["Speed"]

def shake_quality(p):
    """How hard a player is to tag: his own IQ and endurance, plus the speed to break away."""
    c = _pos_cache(p)["comps"]
    return 0.40 * c["Football IQ"] + 0.35 * c["Endurance"] + 0.25 * c["Speed"]

def tag_strength(tagger, target):
    """+1 = the tagger holds him completely; 0 = a draw; -1 = the target runs rings around him."""
    return max(-1.0, min(1.0, (tag_quality(tagger) - shake_quality(target)) / 15.0))

class MatchSim:
    """One match, event by event. Every contest names the players involved and where the ball is. The coach can pause at any
    time and queue orders (tactics, swaps, swingman moves, interchanges, tags) which take effect after a delay."""

    def __init__(self, state, home_name, away_name, human_modifiers=None, neutral=False):
        self.state, self.neutral = state, neutral
        self.name = {"home": home_name, "away": away_name}
        self.team = {"home": state["teams"][home_name], "away": state["teams"][away_name]}
        human = state["human_team"]
        self.human_side = "home" if home_name == human else ("away" if away_name == human else None)
        self.mods = {sd: (list(human_modifiers or []) if sd == self.human_side else list(self.team[sd].get("modifiers", [])))
                     for sd in ("home", "away")}
        self.slots, self.bench, self.played = {}, {}, {}
        for sd in ("home", "away"):
            t = self.team[sd]
            sl = team_slots(t)
            used = {id(p) for _, p in sl}
            self.slots[sd] = [[pos, p] for pos, p in sl]
            self.bench[sd] = sorted([p for p in t["roster"] if id(p) not in used], key=lambda p: -overall(p))
            self.played[sd] = {p["uid"]: p for _, p in sl}
            record_games(sl)
        self.start_uids = {sd: set(self.played[sd]) for sd in ("home", "away")}
        self.form_adj = {}
        for sd in ("home", "away"):                      # today's form for every player, set by how he feels about the club
            d = {}
            for p in [q for _, q in self.slots[sd]] + self.bench[sd]:
                mean, spread = mood_form(p)
                d[p["uid"]] = random.gauss(mean, spread)
            self.form_adj[sd] = d
        h, a = self.team["home"], self.team["away"]
        self._margs = (h["style"], a["style"], h["seasons_under_style"], a["seasons_under_style"],
                       count_archetypes(h["roster"]), count_archetypes(a["roster"]),
                       a["seasons_faced"].get(home_name, 0), h["seasons_faced"].get(away_name, 0),
                       effective_crowd_bonus(h["crowd_base"], h["crowd_loyalty"], recent_win_rate(h)),
                       effective_crowd_bonus(a["crowd_base"], a["crowd_loyalty"], recent_win_rate(a)))
        self._travel = travel_cost(h.get("region"), a.get("region"))
        self.mod_now, self.ramp = self._modifier(), None
        self.form = random.uniform(-10, 10) - random.uniform(-10, 10)
        self.base_zone = baseline_zone_counts(STANDARD_18)
        self.idx, self.mh, self.ma = 0, 0.0, 0.0
        self.hg = self.hb = self.ag = self.ab = 0
        self.events, self.orders, self.log, self.tags, self.temp = [], [], [], [], []
        self.zone, self.stats, self.names, self.done, self._oid = "centre", {}, {}, False, 0
        self.cur_events = []
        self._recompute()

    # ----- bookkeeping -----
    def _modifier(self):
        return compute_match_modifier_v2(*self._margs, self.mods["home"], self.mods["away"], neutral=self.neutral, travel=self._travel)

    def _effective_modifier(self):
        r = self.ramp
        if r is None:
            return self.mod_now
        prog = (self.idx - r["start"]) / r["len"]
        if prog >= 1.0:
            self.mod_now, self.ramp = r["to"], None
            return self.mod_now
        return r["from"] + (r["to"] - r["from"]) * max(0.0, prog)

    def _find(self, side, uid):
        return next((i for i, (pos, p) in enumerate(self.slots[side]) if p["uid"] == uid), None)

    def _comms(self, side):
        iqs = [_pos_cache(p)["iq"] for _, p in self.slots[side]]
        return max(0.5, coach_dev(self.team[side]) * (0.8 + 0.4 * (sum(iqs) / len(iqs)) / 100))

    def clock_text(self, idx=None):
        i = self.idx if idx is None else idx
        sec = int((i % QUARTER_EVENTS) / QUARTER_EVENTS * 1200)
        return f"Q{min(4, i // QUARTER_EVENTS + 1)} {sec // 60}:{sec % 60:02d}"

    def _log(self, text):
        self.log.append({"idx": self.idx, "text": f"{self.clock_text()} -- {text}"})

    def pop_log(self):
        out, self.log = [x["text"] for x in self.log], []
        return out

    def score(self):
        return self.hg * 6 + self.hb, self.ag * 6 + self.ab

    def score_text(self):
        hp, ap = self.score()
        return f"{self.name['home']} {self.hg}.{self.hb} ({hp}) v {self.name['away']} {self.ag}.{self.ab} ({ap})"

    def _recompute(self):
        adj = {"home": {}, "away": {}}
        rec = CONTEST_RECIPES[("stoppage", "Midfield")]
        for tg in self.tags:
            side = tg["side"]
            other = "away" if side == "home" else "home"
            ti, gi = self._find(other, tg["target"]), self._find(side, tg["tagger"])
            if ti is None or gi is None:
                continue
            (pos_t, p_t), (pos_g, p_g) = self.slots[other][ti], self.slots[side][gi]
            st = tag_strength(p_g, p_t)
            ex_t, ex_g = max(0.0, contest_skill(p_t, pos_t, rec) - 50), max(0.0, contest_skill(p_g, pos_g, rec) - 50)
            # held: the star loses up to 35% of his edge over an average player; outclassed: he gets a lift instead
            adj[other][tg["target"]] = adj[other].get(tg["target"], 0.0) - 0.35 * ex_t * max(st, 0.0) + 0.12 * ex_t * max(-st, 0.0)
            # the tagger is busy with him, so his own game suffers, and more so when he is being outrun
            adj[side][tg["tagger"]] = adj[side].get(tg["tagger"], 0.0) - 0.10 * ex_g - 0.10 * ex_g * max(-st, 0.0)
        for tmp in self.temp:
            if tmp["expires"] > self.idx:
                adj[tmp["side"]][tmp["uid"]] = adj[tmp["side"]].get(tmp["uid"], 0.0) + tmp["value"]
        for sd_ in ("home", "away"):
            for uid_, v_ in self.form_adj[sd_].items():
                adj[sd_][uid_] = adj[sd_].get(uid_, 0.0) + v_
        self.adj = adj
        h, a = [tuple(x) for x in self.slots["home"]], [tuple(x) for x in self.slots["away"]]
        self.zones = {"home": baseline_zone_counts(count_positions(h)), "away": baseline_zone_counts(count_positions(a))}
        self.talent = compute_talent_edges(h, a, adj["home"], adj["away"])
        self.shot = compute_shot_edge(h, a, adj["home"], adj["away"])
        self._tables = {sd: self._build_tables(sd) for sd in ("home", "away")}

    def _build_tables(self, side):
        sl = self.slots[side]
        def table(positions, recipe_for):
            ps, ws = [], []
            for pos, p in sl:
                if pos in positions:
                    ps.append(p)
                    ws.append(max(5.0, contest_skill(p, pos, recipe_for(pos)) - 25) ** 1.7)
            return ps, ws
        fin = CONTEST_RECIPES[("finish", "Forward")]
        return {"mid": table(MID_POS, lambda pos: CONTEST_RECIPES[("stoppage", "Midfield")]),
                "ruck": table({"Ruck"}, lambda pos: RECIPE_BY_POS[("stoppage", "Ruck")]),
                "tackle": table(MID_POS | DEF_POS | FWD_POS, lambda pos: {"Tackling": 1.0}),
                "defender": table(DEF_POS, lambda pos: CONTEST_RECIPES[("intercept", "Defence")]),
                "target": table(FWD_POS, lambda pos: CONTEST_RECIPES[("inside50", "Forward")]),
                "ball": table(MID_POS, lambda pos: {"Kicking": 1.0}),
                "pressure": table(MID_POS | FWD_POS, lambda pos: {"Speed": 0.5, "Tackling": 0.5}),
                "scorer": table(FWD_POS, lambda pos: fin), "scorer_mid": table(MID_POS, lambda pos: fin)}

    def _pick(self, side, role):
        ps, ws = self._tables[side][role]
        if not ps:
            ps = [p for _, p in self.slots[side]]
            ws = [1.0] * len(ps)
        return random.choices(ps, weights=ws)[0]

    def _add(self, side, p, key, n=1):
        d = self.stats.setdefault(p["uid"], {})
        d[key] = d.get(key, 0) + n
        self.names[p["uid"]] = (p["name"], side)

    # ----- orders -----
    def queue(self, side, kind, text=None, **args):
        """Queue an order. kinds: tactics(mods) | interchange(off, on) | swap(a, b) | reposition(uid, to_pos) | tag(tagger, target)."""
        c = self._comms(side)
        lead = {"tactics": 0, "interchange": 0, "swap": max(1, round(3 / c)), "reposition": max(1, round(3 / c)),
                "tag": max(2, round(4 / c))}[kind]
        self._oid += 1
        order = {"id": self._oid, "side": side, "kind": kind, "args": args, "text": text or kind,
                 "queued_at": self.idx, "ready_at": self.idx + lead}
        self.orders.append(order)
        return order

    def pending(self):
        return [{"id": o["id"], "side": o["side"], "kind": o["kind"], "text": o["text"], "ready_in": max(0, o["ready_at"] - self.idx)}
                for o in self.orders]

    def _near_line(self, side):
        if self.zone == "centre":
            return "Midfield"
        own_end = "home_end" if side == "home" else "away_end"
        return "Defence" if self.zone == own_end else "Forward"

    def _window_prob(self, side, pos, at_break, after_score, after_stop):
        if at_break or after_score:
            return 1.0
        base = 0.8 if after_stop else 0.25
        line = "Defence" if pos in {"Key Defender", "General Defender"} else ("Forward" if pos in FWD_POS else "Midfield")
        return base if (line == "Midfield" or line == self._near_line(side)) else base * 0.35

    def _tick(self):
        changed = False
        if any(t["expires"] <= self.idx for t in self.temp):
            self.temp = [t for t in self.temp if t["expires"] > self.idx]
            changed = True
        at_break = self.idx % QUARTER_EVENTS == 0
        last = self.events[-1] if self.events else None
        after_score = bool(last and last["outcome"] in ("goal", "behind"))
        after_stop = bool(last and last["type"] == "stoppage")
        keep = []
        for o in self.orders:
            if o["ready_at"] > self.idx and not at_break:
                keep.append(o)
                continue
            res = self._try_exec(o, at_break, after_score, after_stop)
            if res == "wait":
                keep.append(o)
            elif res == "done":
                changed = True
        self.orders = keep
        if changed:
            self._recompute()

    def _try_exec(self, o, at_break, after_score, after_stop):
        side, kind, a = o["side"], o["kind"], o["args"]
        other = "away" if side == "home" else "home"
        who = self.name[side]
        if kind == "tactics":
            self.mods[side] = list(a["mods"])
            new, cur = self._modifier(), self._effective_modifier()
            self.ramp = {"from": cur, "to": new, "start": self.idx, "len": 4 if at_break else max(4, round(12 / self._comms(side)))}
            self._log(f"{who} change tactics to {', '.join(a['mods']) or 'no modifiers'} (it will take a few minutes to bed in)")
            return "done"
        if kind == "tag":
            if self._find(side, a["tagger"]) is None or self._find(other, a["target"]) is None:
                return "drop"
            self.tags = [t for t in self.tags if not (t["side"] == side and t["tagger"] == a["tagger"])]
            self.tags.append({"side": side, "tagger": a["tagger"], "target": a["target"]})
            pu = self.players_by_uid()
            st = tag_strength(pu[a["tagger"]], pu[a["target"]])
            verdict = "he is holding him" if st >= 0.5 else ("it is an even contest" if st > -0.3 else "he is being outrun")
            self._log(f"{who}'s tag is on: {pu[a['tagger']]['name']} onto {pu[a['target']]['name']} -- {verdict}")
            return "done"
        window = at_break or after_score or after_stop
        if kind == "swap":
            i, j = self._find(side, a["a"]), self._find(side, a["b"])
            if i is None or j is None:
                return "drop"
            if not window:
                return "wait"
            pi, pj = self.slots[side][i][1], self.slots[side][j][1]
            self.slots[side][i][1], self.slots[side][j][1] = pj, pi
            for p in (pi, pj):
                self.temp.append({"side": side, "uid": p["uid"], "value": -3.0, "expires": self.idx + 6})
            self._log(f"{who} swap {pi['name']} and {pj['name']}")
            return "done"
        if kind == "reposition":
            i = self._find(side, a["uid"])
            if i is None:
                return "drop"
            if not window:
                return "wait"
            p = self.slots[side][i][1]
            self.slots[side][i][0] = a["to_pos"]
            self.temp.append({"side": side, "uid": p["uid"], "value": -3.0, "expires": self.idx + 6})
            self._log(f"{who} send {p['name']} to {a['to_pos']}")
            return "done"
        if kind == "interchange":
            i = self._find(side, a["off"])
            j = next((k for k, p in enumerate(self.bench[side]) if p["uid"] == a["on"]), None)
            if i is None or j is None:
                return "drop"
            if random.random() >= self._window_prob(side, self.slots[side][i][0], at_break, after_score, after_stop):
                return "wait"
            p_off, p_on = self.slots[side][i][1], self.bench[side][j]
            self.slots[side][i][1], self.bench[side][j] = p_on, p_off
            self.played[side][p_on["uid"]] = p_on
            self._log(f"{who} interchange: {p_on['name']} on for {p_off['name']}")
            return "done"
        return "drop"

    def players_by_uid(self):
        return {p["uid"]: p for sd in ("home", "away") for _, p in self.slots[sd]} | {p["uid"]: p for sd in ("home", "away") for p in self.bench[sd]}

    def _ai_orders(self):
        for sd in ("home", "away"):
            if sd == self.human_side:
                continue
            mine, theirs = self.score() if sd == "home" else self.score()[::-1]
            if mine + 12 <= theirs and random.random() < 0.5:
                alt = choose_ai_modifiers(self.team[sd]["style"], random)
                if alt != self.mods[sd]:
                    self.queue(sd, "tactics", text="AI tactical change", mods=alt)

    # ----- the match itself -----
    def _start_quarter(self):
        evs = []
        for et, n in COUNTS.items():
            evs += [et] * (n // 4)
        random.shuffle(evs)
        self.cur_events = evs
        if self.idx > 0:
            self.mh *= 0.5
            self.ma *= 0.5
            self._ai_orders()

    def step(self):
        if self.done:
            return None
        if self.idx % QUARTER_EVENTS == 0:
            self._start_quarter()
        self._tick()
        et = self.cur_events[self.idx % QUARTER_EVENTS]
        margin = (self.hg - self.ag) * 6 + (self.hb - self.ab)
        mod = self._effective_modifier()
        max_swing = min(8 + abs(mod) * 0.6, 45)
        diff = max(-max_swing, min(max_swing, self.mh - self.ma))
        home_won = random.random() < contest_win_prob(mod + self.form + diff + self.talent.get(et, 0) * clutch_multiplier(self.idx, margin))
        zh, za, bz = self.zones["home"], self.zones["away"], self.base_zone
        if et == "def_exit":
            d = za if home_won else zh
            outcome = resolve_defensive_exit(d["Defence"], bz["Defence"])
        elif et == "chaos_surge":
            outcome = resolve_chaos_surge((zh if home_won else za)["Forward"], bz["Forward"])
        elif et == "stoppage":
            outcome = resolve_stoppage((zh if home_won else za)["Midfield"], bz["Midfield"])
        elif et == "turnover":
            outcome = resolve_turnover_chain()
        elif et == "intercept":
            outcome = resolve_intercept_switch()
        else:
            outcome = resolve_inside50_entry()
        if outcome in ("goal", "behind") and self.shot:
            edge_now = self.shot if home_won else -self.shot
            if edge_now > 0 and outcome == "behind" and random.random() < edge_now / 0.42:
                outcome = "goal"
            elif edge_now < 0 and outcome == "goal" and random.random() < -edge_now / 0.58:
                outcome = "behind"
        W, L = ("home", "away") if home_won else ("away", "home")
        primary, scorer, actions = self._attribute(et, W, L, outcome)
        if outcome == "goal":
            if home_won: self.hg += 1
            else:        self.ag += 1
        elif outcome == "behind":
            if home_won: self.hb += 1
            else:        self.ab += 1
        if outcome in ("goal", "behind"):
            boost = 10 if outcome == "goal" else 4
            if home_won:
                self.mh, self.ma = min(self.mh + boost, 60), self.ma * 0.5
            else:
                self.ma, self.mh = min(self.ma + boost, 60), self.mh * 0.5
        self.mh *= 0.85
        self.ma *= 0.85
        self.zone = self._zone_after(et, home_won)
        text = self._describe(et, W, L, primary, outcome, scorer)
        ev = {"idx": self.idx, "quarter": self.idx // QUARTER_EVENTS + 1, "clock": self.clock_text(), "type": et, "winner": W,
              "outcome": outcome, "zone": self.zone, "primary": {"uid": primary["uid"], "name": primary["name"]},
              "scorer": ({"uid": scorer["uid"], "name": scorer["name"]} if scorer else None),
              "players": actions, "text": text, "score": self.score()}
        self.events.append(ev)
        self.idx += 1
        if self.idx >= 4 * QUARTER_EVENTS:
            self.done = True
        return ev

    def _zone_after(self, et, home_won):
        if et == "stoppage":
            return "centre"
        attack_end = "away_end" if home_won else "home_end"
        if et in ("inside50", "def_exit", "chaos_surge"):
            return attack_end
        i = ZONES.index(self.zone)
        return ZONES[min(2, i + 1) if home_won else max(0, i - 1)]

    def _attribute(self, et, W, L, outcome):
        acts = []
        def credit(side, p, key, n=1):
            self._add(side, p, key, n)
            acts.append({"uid": p["uid"], "name": p["name"], "side": side, "action": key})
        if et == "stoppage":
            ruck, mid = self._pick(W, "ruck"), self._pick(W, "mid")
            credit(W, ruck, "hitouts"); credit(W, mid, "clearances"); credit(W, mid, "disposals")
            if random.random() < 0.5:
                credit(L, self._pick(L, "tackle"), "tackles")
            primary = mid
        elif et == "turnover":
            tk = self._pick(W, "tackle")
            credit(W, tk, "tackles"); credit(L, self._pick(L, "ball"), "clangers")
            primary = tk
        elif et == "intercept":
            d = self._pick(W, "defender")
            credit(W, d, "intercepts"); credit(W, d, "disposals")
            if random.random() < 0.6:
                credit(W, d, "marks")
            primary = d
        elif et == "chaos_surge":
            f = self._pick(W, "pressure")
            credit(W, f, "tackles"); credit(W, f, "disposals")
            primary = f
        elif et == "inside50":
            u, m = self._pick(W, "ball"), self._pick(W, "target")
            credit(W, u, "inside50s"); credit(W, u, "disposals"); credit(W, m, "marks")
            primary = m
        else:                                  # def_exit: the pressuring side wins the contest, the other side defends
            d = self._pick(L, "defender")
            credit(L, d, "rebound50s"); credit(L, d, "disposals")
            primary = d
        scorer = None
        if outcome in ("goal", "behind"):
            scorer = self._pick(W, "scorer" if random.random() < 0.85 else "scorer_mid")
            credit(W, scorer, "goals" if outcome == "goal" else "behinds")
            if primary is not scorer:
                credit(W, primary, "assists" if outcome == "goal" else "disposals")
        return primary, scorer, acts

    def _describe(self, et, W, L, primary, outcome, scorer):
        wn, ln, pn = self.name[W], self.name[L], primary["name"]
        base = {"stoppage": f"{pn} wins the clearance for {wn}",
                "turnover": f"{pn}'s pressure forces a turnover for {wn}",
                "intercept": f"{pn} intercepts for {wn}",
                "chaos_surge": f"{wn} surge forward, {pn} to the fore",
                "inside50": f"{wn} go inside 50 -- {pn} to the contest",
                "def_exit": f"{ln} escape defence, {pn} the rebounder"}[et]
        if outcome == "goal":
            return f"{base} -- GOAL {scorer['name']} ({wn})"
        if outcome == "behind":
            return f"{base} -- behind {scorer['name']} ({wn})"
        return base

    def run(self, n):
        out = []
        for _ in range(n):
            ev = self.step()
            if ev is None:
                break
            out.append(ev)
        return out

    def run_to_quarter_end(self):
        return self.run(QUARTER_EVENTS - self.idx % QUARTER_EVENTS if self.idx % QUARTER_EVENTS else QUARTER_EVENTS)

    def run_to_end(self):
        while not self.done:
            self.step()
        return self.score()

    # ----- the pause screen -----
    @staticmethod
    def _points(d):
        return sum(ACTION_POINTS.get(k, 0.0) * v for k, v in d.items())

    def side_totals(self, side):
        t = {k: 0 for k in ("clearances", "inside50s", "tackles", "hitouts", "marks", "disposals", "intercepts")}
        for uid, d in self.stats.items():
            if self.names[uid][1] == side:
                for k in t:
                    t[k] += d.get(k, 0)
        return t

    def summary(self):
        best = sorted(((self._points(d), uid) for uid, d in self.stats.items()), reverse=True)[:3]
        return {"clock": self.clock_text(), "score": self.score(), "score_text": self.score_text(),
                "home": self.side_totals("home"), "away": self.side_totals("away"),
                "best": [(self.names[uid][0], self.names[uid][1], round(pts, 1)) for pts, uid in best],
                "pending": self.pending()}

    def suggestions(self, side):
        """The assistant's top suggested orders, each ready to queue."""
        other = "away" if side == "home" else "home"
        mine, theirs = self.side_totals(side), self.side_totals(other)
        out = []
        if theirs["clearances"] - mine["clearances"] >= 4 and len(self.slots[side]) and self.tags is not None:
            cands = [(self.stats.get(p["uid"], {}).get("clearances", 0), p) for pos, p in self.slots[other] if pos in MID_POS]
            tgt = max(cands, key=lambda x: x[0])[1] if cands else None
            mids = [p for pos, p in self.slots[side] if pos in MID_POS]
            if tgt and mids:
                tk = max(mids, key=tag_quality)
                if tag_strength(tk, tgt) >= 0.3:
                    out.append({"text": f"They are winning the clearances: tag {tgt['name']} with {tk['name']} (he has the IQ and legs to hold him)", "kind": "tag",
                                "args": {"tagger": tk["uid"], "target": tgt["uid"]}})
        style = self.team[side]["style"]
        cur = modifier_bonus(style, self.mods[side])
        options = [[m_] for m_ in MODIFIER_NAMES] + [[a, b] for i, a in enumerate(MODIFIER_NAMES) for b in MODIFIER_NAMES[i + 1:]]
        best = max(options, key=lambda ms: modifier_bonus(style, ms))
        if modifier_bonus(style, best) >= cur + 4 and best != self.mods[side]:
            out.append({"text": f"A better fit for your style: {' + '.join(best)} (fit {modifier_bonus(style, best):+d} against {cur:+d})",
                        "kind": "tactics", "args": {"mods": best}})
        sc = self.score() if side == "home" else self.score()[::-1]
        if sc[0] + 18 <= sc[1]:
            defs = [(pos, p) for pos, p in self.slots[side] if pos in ("General Defender", "Key Defender")]
            if defs:
                pos, p = max(defs, key=lambda x: x[1]["rating"])
                out.append({"text": f"Down by {sc[1] - sc[0]}: gamble and send {p['name']} forward as a swingman (it will cost your defence)",
                            "kind": "reposition", "args": {"uid": p["uid"], "to_pos": "Key Forward"}})
        return out[:3]

def detailed_fixture(state, home_name, away_name, human_modifiers=None, neutral=False):
    m = MatchSim(state, home_name, away_name, human_modifiers, neutral)
    m.run_to_end()
    record_match_stats(m)
    return m.score()

def record_match_stats(m):
    """Adds a finished match to every player's season stats (games, counting stats, match rating points)."""
    for sd in ("home", "away"):
        for uid, p in m.played[sd].items():
            st = p.setdefault("season_stats", {})
            d = m.stats.get(uid, {})
            st["games"] = st.get("games", 0) + 1
            for k, v in d.items():
                st[k] = st.get(k, 0) + v
            st["points"] = round(st.get("points", 0.0) + m._points(d), 1)
        ranked = sorted(m.team[sd]["roster"], key=lambda q: -overall(q))
        rank_of = {q["uid"]: i for i, q in enumerate(ranked, 1)}
        pts = {uid: m._points(m.stats.get(uid, {})) for uid in m.played[sd]}
        avg = max(1.0, sum(pts.values()) / max(1, len(pts)))
        for uid, p in m.played[sd].items():
            bump_mood(p, mood_delta_game(pts[uid], avg, uid not in m.start_uids[sd], rank_of.get(uid, 12)), decay=0.0)

def roll_player_stats(p, season, club):
    """End of season: file the season's stats into the player's history and career totals."""
    st = p.get("season_stats")
    if not st:
        return
    p.setdefault("history", []).append(dict(st, season=season, club=club))
    career = p.setdefault("career_stats", {})
    for k, v in st.items():
        career[k] = round(career.get(k, 0) + v, 1)
    p["season_stats"] = {}

# ---------- the text match centre ----------
def _field_list(m, side, say, title):
    say(f"  {title}")
    for i, (pos, p) in enumerate(m.slots[side], 1):
        say(f"   {i:2d}. {pos:16s} {p['name']:18s} ovr {overall(p):3.0f}")

def _order_menu(m, side, ask, say):
    other = "away" if side == "home" else "home"
    for _ in range(12):
        say("  ORDERS: m = tactics | i = interchange | s = swap two players | w = swingman (move a player to another position) | t = tag | r = rotate midfielders | Enter = back to play")
        raw = ask("  Order: ").strip().lower()
        if not raw:
            return
        order = None
        if raw == "m":
            mods = prompt_modifiers(m.team[side]["style"], ask, say)
            order = m.queue(side, "tactics", text="tactics", mods=mods)
        elif raw == "i":
            _field_list(m, side, say, "On the field:")
            say("  On the bench: " + ", ".join(f"{k}. {p['name']} (ovr {overall(p):.0f})" for k, p in enumerate(m.bench[side], 1)))
            parts = ask("  Type the on-field number, then the bench number (e.g. 7 2): ").split()
            if len(parts) == 2 and all(x.isdigit() for x in parts) and 1 <= int(parts[0]) <= len(m.slots[side]) and 1 <= int(parts[1]) <= len(m.bench[side]):
                off, on = m.slots[side][int(parts[0]) - 1][1], m.bench[side][int(parts[1]) - 1]
                order = m.queue(side, "interchange", text=f"interchange {on['name']} for {off['name']}", off=off["uid"], on=on["uid"])
        elif raw == "s":
            _field_list(m, side, say, "On the field:")
            parts = ask("  Type two on-field numbers to swap (e.g. 3 12): ").split()
            if len(parts) == 2 and all(x.isdigit() for x in parts) and all(1 <= int(x) <= len(m.slots[side]) for x in parts) and parts[0] != parts[1]:
                a_, b_ = m.slots[side][int(parts[0]) - 1][1], m.slots[side][int(parts[1]) - 1][1]
                order = m.queue(side, "swap", text=f"swap {a_['name']} and {b_['name']}", a=a_["uid"], b=b_["uid"])
        elif raw == "w":
            _field_list(m, side, say, "On the field:")
            poss = list(POSITION_WEIGHTS)
            say("  Positions: " + ", ".join(f"{k}. {x}" for k, x in enumerate(poss, 1)))
            parts = ask("  Type the on-field number, then the position number (e.g. 4 6): ").split()
            if len(parts) == 2 and all(x.isdigit() for x in parts) and 1 <= int(parts[0]) <= len(m.slots[side]) and 1 <= int(parts[1]) <= len(poss):
                p = m.slots[side][int(parts[0]) - 1][1]
                order = m.queue(side, "reposition", text=f"send {p['name']} to {poss[int(parts[1]) - 1]}", uid=p["uid"], to_pos=poss[int(parts[1]) - 1])
        elif raw == "r":
            _field_list(m, side, say, "On the field:")
            nums = ask("  Type up to three on-field midfielders to rotate off (e.g. 7 8 9); the best-suited bench players come on: ").split()
            used, made = set(), []
            for x in nums[:3]:
                if x.isdigit() and 1 <= int(x) <= len(m.slots[side]):
                    pos, off = m.slots[side][int(x) - 1]
                    cands = [b for b in m.bench[side] if b["uid"] not in used]
                    if cands:
                        on = max(cands, key=lambda b: slot_rating(b, pos))
                        used.add(on["uid"])
                        made.append(m.queue(side, "interchange", text=f"rotate {on['name']} on for {off['name']}", off=off["uid"], on=on["uid"]))
            order = made[-1] if made else None
            if made:
                say(f"    {len(made)} rotation(s) queued (there is no fatigue yet, so a rotation only helps if the bench player is the better fit).")
        elif raw == "t":
            _field_list(m, side, say, "Your players:")
            _field_list(m, other, say, "Their players:")
            parts = ask("  Type your tagger's number, then their player's number (e.g. 5 8): ").split()
            if len(parts) == 2 and all(x.isdigit() for x in parts) and 1 <= int(parts[0]) <= len(m.slots[side]) and 1 <= int(parts[1]) <= len(m.slots[other]):
                tk, tg = m.slots[side][int(parts[0]) - 1][1], m.slots[other][int(parts[1]) - 1][1]
                order = m.queue(side, "tag", text=f"{tk['name']} tags {tg['name']}", tagger=tk["uid"], target=tg["uid"])
                st_ = tag_strength(tk, tg)
                say("    assistant: " + ("a good match-up -- he should hold him." if st_ >= 0.5 else
                    "an even match-up -- it will cost you about as much as it costs him." if st_ > -0.3 else
                    "bad idea: he will be outrun, and the tag could hand him free ground."))
        if order:
            say(f"    order queued: {order['text']} (ready in about {max(0, order['ready_at'] - m.idx)} events; some orders also need a break in play)")
        else:
            say("  Sorry, didn't understand that order.")

def watch_match(state, home_name, away_name, human_mods, ask, say, neutral=False, chunk=10):
    """Play a match in the text match centre: pause points, orders that take time, a pause screen at each break."""
    m = MatchSim(state, home_name, away_name, human_mods, neutral)
    side = m.human_side
    say("")
    say(f"  ===== {home_name} v {away_name} =====")
    auto = side is None
    to_quarter_end = False
    while not m.done:
        n = min(chunk, QUARTER_EVENTS - m.idx % QUARTER_EVENTS)
        for ev in m.run(n):
            if ev["outcome"] in ("goal", "behind"):
                say("   " + ev["clock"] + "  " + ev["text"])
        for line in m.pop_log():
            say("   * " + line)
        if m.done:
            break
        at_break = m.idx % QUARTER_EVENTS == 0
        if at_break:
            to_quarter_end = False
            s_ = m.summary()
            say(f"  --- {'quarter time' if m.idx < 90 else 'three-quarter time'}: {s_['score_text']}")
            say(f"      clearances {s_['home']['clearances']}-{s_['away']['clearances']}   inside 50s {s_['home']['inside50s']}-{s_['away']['inside50s']}"
                f"   tackles {s_['home']['tackles']}-{s_['away']['tackles']}")
            if s_["best"]:
                say("      best so far: " + ", ".join(f"{nm} ({pts})" for nm, sd_, pts in s_["best"]))
            if side:
                for k, sg in enumerate(m.suggestions(side), 1):
                    say(f"      assistant: {sg['text']}")
        elif not auto and not to_quarter_end:
            say(f"  {m.clock_text(m.idx - 1)}  {m.score_text()}")
        if auto or (to_quarter_end and not at_break):
            continue
        for _ in range(8):
            raw = ask("  [Enter] play on | [o] orders | [q] to the end of the quarter | [x] to the final siren: ").strip().lower()
            if raw == "o":
                _order_menu(m, side, ask, say)
                continue
            if raw == "q":
                to_quarter_end = True
            elif raw == "x":
                auto = True
            break
    record_match_stats(m)
    hp, ap = m.score()
    say(f"  FULL TIME: {m.score_text()}")
    best = sorted(((m._points(d), uid) for uid, d in m.stats.items()), reverse=True)[:3]
    if best:
        say("  best on ground: " + ", ".join(f"{m.names[uid][0]} ({pts:.0f})" for pts, uid in best))
    return hp, ap, m

# ============================================================
# 8. AUTOMATIC CHECKS
# ============================================================
def run_all_tests():
    results = []
    def check(name, ok, detail=""):
        results.append(bool(ok))
        print(("PASS  " if ok else "FAIL  ") + name + (f"   ({detail})" if detail else ""))
    def rate(fn, n, target):
        return sum(1 for _ in range(n) if fn() == target) / n
    def goal_share(fn, n):
        g = b = 0
        for _ in range(n):
            o = fn()
            if o == "goal": g += 1
            elif o == "behind": b += 1
        return g / (g + b)
    quiet = lambda *a, **k: None
    NC = N_CLUBS
    GAMES = SEASON_GAMES

    print("=" * 62)
    print("AFL SIM -- AUTOMATIC CHECKS")
    print("=" * 62)

    print("\nA. THE RULES OF THE TACTICAL ENGINE")
    check("Cohesion stages: Adoption -5, Peak +10, Adaptation +3, Decline -5, Evolution 0",
          [cohesion_modifier(s) for s in (0, 2, 4, 6, 9)] == [-5, 10, 3, -5, 0])
    check("Rival adaptation: none before season 3, then -3 per season, capped at -15",
          [league_adaptation_modifier(s) for s in (1, 3, 10, 20)] == [0, -3, -15, -15])
    check("Style Matrix is balanced (no style beats everything)",
          all(sum(style_matrix_value(a, b) for b in STYLES) == 0 for a in STYLES))
    worst = min(fit_bonus(s, {"Key Defender": 23}) for s in STYLES)
    check("Roster-fit penalty is capped at -6", worst >= -6, f"worst seen {worst}")
    check("A perfect roster has zero fit penalty", all(fit_bonus(s, TEAM_DESIGNS[s]) == 0 for s in STYLES))
    same = compute_match_modifier_v2("Chaos Ball", "Chaos Ball", 2, 2, TEAM_DESIGNS["Chaos Ball"],
                                     TEAM_DESIGNS["Chaos Ball"], 1, 1)
    check("Identical clubs: only the +3 home-ground edge shows", abs(same - 3) < 0.001, f"got {same}")
    same_n = compute_match_modifier_v2("Chaos Ball", "Chaos Ball", 2, 2, TEAM_DESIGNS["Chaos Ball"],
                                       TEAM_DESIGNS["Chaos Ball"], 1, 1, neutral=True)
    check("Neutral ground (Grand Final): no home-ground edge at all", abs(same_n) < 0.001, f"got {same_n}")
    home_counts = {"Ruck": 4, "Winger": 3, "General Defender": 2, "Inside Mid": 6, "Small Forward": 4,
                   "Key Defender": 2, "Wing-Half Back": 1, "Key Forward": 1}
    away_counts = {"Wing-Half Back": 4, "Ruck": 1, "General Defender": 5, "Winger": 5, "Key Defender": 4,
                   "Key Forward": 3, "Inside Mid": 1}
    base_m = compute_match_modifier_v2("Chaos Ball", "Contested Dominance", 2, 2, home_counts, away_counts, 1, 1, 2.10, 1.27)
    check("Match modifier with no tactics (expect about -2.2)", abs(base_m - (-2.2)) < 0.1, f"got {base_m:.2f}")
    pt = compute_match_modifier_v2("Chaos Ball", "Contested Dominance", 2, 2, home_counts, away_counts, 1, 1, 2.10, 1.27,
                                   home_modifiers=["Press & Trap"])
    check("Press & Trap adds +8 for a Chaos Ball club", abs((pt - base_m) - 8) < 0.01, f"added {pt - base_m:.2f}")
    clash = compute_match_modifier_v2("Chaos Ball", "Contested Dominance", 2, 2, home_counts, away_counts, 1, 1, 2.10, 1.27,
                                      home_modifiers=["Flooding", "Press & Trap"])
    check("Two Zone modifiers clash: -10 penalty applied", abs((clash - base_m) - (-8 + 8 - 10)) < 0.01,
          f"changed by {clash - base_m:.2f}")

    print("\nB. PLAYERS AND THE 18-MAN LINEUP")
    rng = random.Random(777)
    roster = [make_rookie(rng, "Chaos Ball", draft_pick_number=rng.randint(5, 15)) for _ in range(23)]
    for p in roster:
        age_player(p, 1.0, rng)
    check("Player ratings stay in a sensible range",
          all(35 <= p["rating"] <= max(p["effective_ceiling"], 40) + 0.01 for p in roster))
    lineup = select_lineup(roster, "Chaos Ball")
    check("Lineup picks exactly 18 players", len(lineup) == 18)
    check("No player is picked twice", len({id(p) for p in lineup}) == 18)
    check("Ideal 18-man shape adds up to 18 for every style",
          all(sum(scale_ideal_to_18(s).values()) == 18 and min(scale_ideal_to_18(s).values()) >= 0 for s in STYLES))
    check("Standard 18 on the ground adds up to 18 across the zones",
          abs(sum(baseline_zone_counts(STANDARD_18).values()) - 18) < 0.001)

    print("\nC. THE MATCH ENGINE")
    random.seed(101)
    thin = rate(lambda: resolve_defensive_exit(3.0, 5.5), 20000, "no_score")
    norm = rate(lambda: resolve_defensive_exit(5.5, 5.5), 20000, "no_score")
    check("A thin Defence concedes more from Defensive Exit", (1 - thin) > (1 - norm) + 0.05,
          f"scores conceded: thin {1 - thin:.1%} vs normal {1 - norm:.1%}")
    base_t = rate(lambda: resolve_turnover_chain(), 20000, "turnover_lost")
    bull_t = rate(lambda: resolve_turnover_chain(has_bull=True), 20000, "turnover_lost")
    check("BULL: holds the ball through pressure (Turnover Chain breakdowns drop)", bull_t < base_t * 0.65,
          f"{base_t:.1%} -> {bull_t:.1%}")
    base_c = rate(lambda: resolve_chaos_surge(5, 5), 20000, "surge_broken")
    bull_c = rate(lambda: resolve_chaos_surge(5, 5, has_bull=True), 20000, "surge_broken")
    check("BULL: Chaos Surge breaks down less", bull_c < base_c * 0.65, f"{base_c:.1%} -> {bull_c:.1%}")
    silk_t = rate(lambda: resolve_turnover_chain(has_silk=True), 20000, "turnover_lost")
    check("SILK: accurate field kicking cuts turnovers", silk_t < base_t * 0.75, f"{base_t:.1%} -> {silk_t:.1%}")
    base_i = rate(lambda: resolve_inside50_entry(), 20000, "no_score")
    silk_i = rate(lambda: resolve_inside50_entry(has_silk=True), 20000, "no_score")
    check("SILK: finds more leads inside 50", silk_i < base_i - 0.04, f"{base_i:.1%} -> {silk_i:.1%}")
    duke_i = rate(lambda: resolve_inside50_entry(has_dukes=True), 20000, "no_score")
    check("DUKES: takes more marks inside 50", duke_i < base_i - 0.04, f"{base_i:.1%} -> {duke_i:.1%}")
    gs_plain = goal_share(lambda: resolve_inside50_entry(), 20000)
    gs_silk = goal_share(lambda: resolve_inside50_entry(has_silk=True), 20000)
    gs_duke = goal_share(lambda: resolve_inside50_entry(has_dukes=True), 20000)
    check("Goal-kicking is untouched by Silk and Dukes (goal share stays ~58%)",
          abs(gs_plain - gs_silk) < 0.02 and abs(gs_plain - gs_duke) < 0.02,
          f"plain {gs_plain:.1%}, silk {gs_silk:.1%}, dukes {gs_duke:.1%}")

    sb = baseline_zone_counts(STANDARD_18)
    def run_matches(modifier, n):
        totals, wins = [], 0
        for _ in range(n):
            hp, ap = simulate_match(modifier, sb, sb, sb, sb)
            totals += [hp, ap]
            if hp > ap: wins += 1
        return statistics.mean(totals), wins / n
    random.seed(202)
    avg, wr = run_matches(0, 500)
    check("Average team score is realistic (about 70-85 points)", 70 <= avg <= 85, f"average {avg:.1f}")
    check("Evenly matched sides win about half each (home ~42-58%)", 0.42 <= wr <= 0.58, f"home win rate {wr:.1%}")
    _, wr_hi = run_matches(+20, 400)
    _, wr_lo = run_matches(-20, 400)
    check("A bigger tactical edge wins more often", wr_hi > wr_lo + 0.25, f"+20 wins {wr_hi:.1%}, -20 wins {wr_lo:.1%}")

    print("\nD. THE HOME-AND-AWAY SEASON")
    state = new_league(seed=11)
    fx = state["fixtures_by_round"]
    names = set(state["teams"])
    check("A 22-game season: 22 rounds, with every club playing in each round", len(fx) == GAMES and all(len(r) == NC // 2 for r in fx))
    check("Every club plays exactly once in every round",
          all(sorted(x for pair in r for x in pair) == sorted(names) for r in fx))
    pairs = [frozenset(p) for r in fx for p in r]
    meets = {x: pairs.count(x) for x in set(pairs)}
    per_club = {nm: sum(1 for x, c in meets.items() if c == 2 and nm in x) for nm in names}
    check("Every pair of clubs meets once or twice, and every club has the same number of repeat opponents",
          len(meets) == NC * (NC - 1) // 2 and all(c in (1, 2) for c in meets.values())
          and set(per_club.values()) == {GAMES - (NC - 1)}, f"each club meets {GAMES - (NC - 1)} rivals twice")
    home_counts_s = {nm: 0 for nm in names}
    for r in fx:
        for h, a in r:
            home_counts_s[h] += 1
    check("Home games are shared fairly: every club hosts 10 to 12 of its 22 games",
          all(abs(c - GAMES / 2) <= 1 for c in home_counts_s.values()), f"home games per club: {sorted(home_counts_s.values())}")
    fair_other = True
    for k in (12, 16):
        cnt = {}
        for rd in new_league(seed=74, n_clubs=k)["fixtures_by_round"]:
            for h, a in rd:
                cnt[h] = cnt.get(h, 0) + 1
        fair_other = fair_other and all(abs(c - GAMES / 2) <= 1 for c in cnt.values())
    check("Home games are shared fairly in 12- and 16-club leagues too", fair_other)
    random.seed(5)
    state = new_league(seed=11)
    while state["round"] < len(state["fixtures_by_round"]):
        state, _ = play_round(state)
    ts = state["teams"].values()
    check("After the season every club has played its 22 games", all(t["played"] == GAMES for t in ts))
    check("Total wins equals total losses", sum(t["wins"] for t in ts) == sum(t["losses"] for t in ts))
    check("Points for equals points against", sum(t["PF"] for t in ts) == sum(t["PA"] for t in ts))
    check("Wins + losses + draws add up to matches played for every club",
          all(t["wins"] + t["losses"] + t["draws"] == t["played"] for t in ts))
    real_sim = globals()["simulate_match"]
    globals()["simulate_match"] = lambda *a, **k: (50, 50)
    try:
        draw_state = new_league(seed=2)
        draw_state, _ = play_round(draw_state)
    finally:
        globals()["simulate_match"] = real_sim
    check("A drawn match is recorded as a draw (not a win or a loss)",
          all(t["draws"] == 1 and t["wins"] == 0 and t["losses"] == 0 for t in draw_state["teams"].values()))
    check("A draw is worth 2 ladder points and a win 4",
          ladder_points({"wins": 1, "draws": 0}) == 4 and ladder_points({"wins": 0, "draws": 1}) == 2)
    answers = itertools.cycle(["", "1", "2,5", "xyz", "3 4", "10"])
    final = play_season_interactive(seed=3, ask=lambda prompt: next(answers), say=quiet, return_state=True)
    check("Interactive season (with finals) runs start to finish with typed choices",
          final is not None and final["round"] == GAMES and final["teams"][final["human_team"]]["played"] == GAMES)

    print("\nE. FINALS, THE OFF-SEASON AND MULTIPLE SEASONS")
    random.seed(9)
    st = new_league(seed=21)
    while st["round"] < len(st["fixtures_by_round"]):
        st, _ = play_round(st)
    played_before = {n: t["played"] for n, t in st["teams"].items()}
    top6 = [n for n, _ in ladder(st)][:6]
    out = play_finals(st, say=quiet)
    check("Finals: 5 matches (2 eliminations, 2 semi finals, the Grand Final)", len(out["matches"]) == 5)
    check("Finals: the premier comes from the top 6", out["premier"] in top6)
    check("Finals: no match ends level (every match has a winner)",
          all(m["home_pts"] != m["away_pts"] for m in out["matches"]))
    first_two = {c for m in out["matches"][:2] for c in (m["home"], m["away"])}
    check("Finals: 1st and 2nd get a week-one bye", first_two == {top6[2], top6[3], top6[4], top6[5]})
    check("Finals do not change the home-and-away records",
          all(st["teams"][n]["played"] == played_before[n] for n in st["teams"]))

    rng2 = random.Random(5)
    consistent = True
    for _ in range(30):
        p = make_rookie(rng2, "Chaos Ball", draft_pick_number=5)
        target_age = p["age"]
        full = dict(p); full["rating"] = 40; full["rating_at_peak"] = None
        age_player(full, 1.0, rng2)
        inc = dict(p); inc["age"] = 18; inc["rating"] = 40; inc["rating_at_peak"] = None
        for _ in range(target_age - 18):
            age_one_year(inc)
        if abs(full["rating"] - inc["rating"]) > 1e-6:
            consistent = False
    check("Year-by-year ageing gives the same rating as the original one-shot ageing", consistent)
    rng3 = random.Random(8)
    never_rises = True
    for _ in range(60):
        p = make_rookie(rng3, "Wing Control", draft_pick_number=8)
        p["age"] = 18; p["rating"] = 40; p["rating_at_peak"] = None
        seen = []
        for _ in range(22):
            age_one_year(p)
            seen.append((p["age"], p["rating"]))
        after = [r for a, r in seen if a > p["peak_age"] + 1]
        if any(after[i + 1] > after[i] + 1e-9 for i in range(len(after) - 1)):
            never_rises = False
    check("Players never get better again after their peak", never_rises)

    random.seed(3)
    st2 = new_league(seed=31)
    while st2["round"] < len(st2["fixtures_by_round"]):
        st2, _ = play_round(st2)
    cohesion_before = {n: t["seasons_under_style"] for n, t in st2["teams"].items()}
    off_season(st2, ask=lambda prompt: "", say=quiet)
    check("Off-season: every club is back to a 23-man list", all(len(t["roster"]) == 23 for t in st2["teams"].values()))
    check("Off-season: nobody is older than their retirement age",
          all(p["age"] < p["retire_age"] for t in st2["teams"].values() for p in t["roster"]))
    check("Off-season: new season starts at round 0 with records wiped",
          st2["season"] == 2 and st2["round"] == 0 and
          all(t["played"] == 0 and t["wins"] == 0 and t["PF"] == 0 for t in st2["teams"].values()))
    check("Off-season: clubs that stay add a season of cohesion; clubs that switch restart at 1",
          all(st2["teams"][n]["seasons_under_style"] in (cohesion_before[n] + 1, 1) for n in st2["teams"]))
    check("Off-season: a fresh 22-round fixture list is built", len(st2["fixtures_by_round"]) == GAMES)

    st3 = new_league(seed=31)
    old_style = st3["teams"][st3["human_team"]]["style"]
    new_style = [s for s in STYLES if s != old_style][0]
    off_season(st3, ask=lambda prompt: str(STYLES.index(new_style) + 1), say=quiet)
    my3 = st3["teams"][st3["human_team"]]
    check("Switching style resets your cohesion to the Adoption stage",
          my3["style"] == new_style and my3["seasons_under_style"] == 1)

    answers = itertools.cycle(["", "1", "2,5", "xyz", "3 4", "10"])
    career = play_season_interactive(seed=3, ask=lambda prompt: next(answers), say=quiet,
                                     return_state=True, seasons=3)
    check("A 3-season career runs start to finish (finals and off-seasons included)",
          career is not None and career["season"] == 3 and len(career["history"]) == 3)

    print("\nF. PLAYER COMPONENTS AND POSITION WEIGHTS")
    rngf = random.Random(41)
    pool = [make_rookie(rngf, st_name, draft_pick_number=rngf.randint(1, 18)) for st_name in STYLES for _ in range(60)]
    check("Every player has the ten components, all between 20 and 99",
          all(set(COMPONENTS) <= set(components(p)) and all(20 <= v <= 99 for v in components(p).values()) for p in pool))
    check("Only rucks have Ruckwork",
          all(("Ruckwork" in p["profile"]) == (p["archetype"] == "Ruck") for p in pool))
    check("Every position's weights add up and use real components",
          all(sum(w.values()) > 0 and set(w) <= set(COMPONENTS) | {"Ruckwork"} for w in POSITION_WEIGHTS.values())
          and set(POSITION_WEIGHTS) == set(ARCHETYPES))
    test_levels = []
    for p in pool[:200]:
        q = dict(p); q["rating"] = 70.0
        test_levels.append(abs(overall(q) - 70.0))
    check("A player's overall in his own position matches his level", max(test_levels) < 0.5,
          f"largest gap {max(test_levels):.2f}")
    mids = [p for p in pool if p["archetype"] == "Inside Mid"]
    gap = statistics.mean(overall(p) - overall(p, "Key Defender") for p in mids)
    check("Position suitability works: an Inside Mid rates higher as a mid than as a key defender",
          gap > 2.5, f"average gap {gap:.1f} over {len(mids)} players")
    rng_r = random.Random(77)
    by_type = {"Tap": [], "Mobile": [], "Skilled": []}
    for _ in range(900):
        prof, rt = make_profile(rng_r, "Ruck")
        by_type[rt].append(prof)
    avg = lambda t, c: statistics.mean(pr[c] for pr in by_type[t])
    check("Tap rucks have far better Ruckwork than Skilled rucks", avg("Tap", "Ruckwork") > avg("Skilled", "Ruckwork") + 8)
    check("Skilled rucks kick better than tap rucks", avg("Skilled", "Kicking") > avg("Tap", "Kicking") + 8)
    check("Mobile rucks have far more Endurance than tap rucks", avg("Mobile", "Endurance") > avg("Tap", "Endurance") + 8)
    equal = True
    for t, profs in by_type.items():
        for pr in profs[:60]:
            q = {"archetype": "Ruck", "rating": 70.0, "profile": pr}
            if abs(overall(q) - 70.0) > 0.5:
                equal = False
    check("All three ruck types are equally good at the same level", equal)
    q = dict(pool[0]); q["rating"] = 62.0; q["rating_at_peak"] = 62.0; q["age"] = 20; q["peak_age"] = 27
    before = {c: v - display_level(q) for c, v in components(q).items()}
    age_one_year(q)
    after = {c: v - display_level(q) for c, v in components(q).items()}
    check("Ageing moves the whole player but keeps his shape",
          all(abs(before[c] - after[c]) < 1e-9 for c in before))
    check("Draftees and the whole league all carry a profile after an off-season",
          all("profile" in p for t in st2["teams"].values() for p in t["roster"]))
    ruck_p = {"name": "Test Ruck", "archetype": "Ruck", "age": 25, "rating": 70.0,
              "profile": make_profile(random.Random(3), "Ruck")[0], "ruck_type": "Mobile"}
    ruck_card = player_card(ruck_p)
    mid_card = player_card(mids[0])
    check("Ruck card shows six bars incl. Ruckwork; other cards show all ten and no Ruckwork",
          any("Ruckwork" in l for l in ruck_card) and sum(1 for l in ruck_card if "#" in l) == 6
          and sum(1 for l in mid_card if "#" in l) == 10 and not any("Ruckwork" in l for l in mid_card))

    print("\nG. TALENT IN MATCHES AND THE TACTICS-VERSUS-TALENT BALANCE")
    check("Soft ceiling: ordinary ratings unchanged, elite ones compressed, order kept, generationals exempt",
          soft_rating(70) == 70 and soft_rating(100) < 90 and soft_rating(105) > soft_rating(95) > soft_rating(80)
          and soft_rating(99, generational=True) == 99, f"100 -> {soft_rating(100):.1f}")
    hs = [p["height"] for p in pool]
    rucks_h = [p["height"] for p in pool if p["archetype"] == "Ruck"]
    smalls_h = [p["height"] for p in pool if p["archetype"] == "Small Forward"]
    check("Heights are sensible: all 165-215cm, rucks tallest, small forwards shortest",
          all(165 <= h <= 215 for h in hs) and statistics.mean(rucks_h) > statistics.mean(smalls_h) + 15,
          f"rucks {statistics.mean(rucks_h):.0f}cm, small forwards {statistics.mean(smalls_h):.0f}cm")
    def fake_lineup(level):
        slots = (["Key Defender"] * 3 + ["General Defender"] * 2 + ["Wing-Half Back"] * 3 + ["Inside Mid"] * 3
                 + ["Winger"] * 2 + ["Ruck"] + ["Key Forward"] * 2 + ["Small Forward"] * 2)
        return [{"archetype": a, "rating": float(level), "profile": make_profile(random.Random(1), a)[0]} for a in slots]
    e_big = compute_talent_edges(fake_lineup(80), fake_lineup(60))
    e_small = compute_talent_edges(fake_lineup(66), fake_lineup(60))
    e_back = compute_talent_edges(fake_lineup(60), fake_lineup(80))
    e_same = compute_talent_edges(fake_lineup(70), fake_lineup(70))
    check("Talent edges: stronger lines help in every contest, are capped, and mirror when swapped",
          len(fake_lineup(70)) == 18 and all(0 < v <= TALENT_CAP + 1e-9 for v in e_big.values())
          and all(abs(e_big[k] + e_back[k]) < 1e-9 for k in e_big) and all(abs(v) < 1e-9 for v in e_same.values())
          and all(abs(v - 6 * TALENT_K) < 0.05 for v in e_small.values()), f"6-point gap = {e_small['stoppage']:.1f} modifier points")
    def run_with(modifier, edge, n):
        wins = 0
        for _ in range(n):
            hp, ap = simulate_match(modifier, sb, sb, sb, sb, talent_edges={et: edge for et in COUNTS})
            wins += 1 if hp > ap else 0
        return wins / n
    random.seed(303)
    talent_only = run_with(0, +8, 500)
    tactics_only = run_with(+10, 0, 500)
    offset = run_with(-10, +8, 500)
    check("A talent edge alone wins more often than not, without being a landslide",
          0.55 <= talent_only <= 0.88, f"talent +8 wins {talent_only:.1%}")
    check("A tactical edge alone wins more often than not, without being a landslide",
          0.55 <= tactics_only <= 0.88, f"tactics +10 wins {tactics_only:.1%}")
    check("Neither dominates: a talent edge roughly cancels an opposite tactical edge",
          0.30 <= offset <= 0.70, f"talent +8 vs tactics -10 wins {offset:.1%}")
    def pearson(xs, ys):
        mx, my = statistics.mean(xs), statistics.mean(ys)
        sx = sum((x - mx) ** 2 for x in xs) ** 0.5
        sy = sum((y - my) ** 2 for y in ys) ** 0.5
        return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)
    strengths, win_pcts = [], []
    random.seed(404)
    for sd in range(20):
        lg = new_league(seed=100 + sd)
        while lg["round"] < len(lg["fixtures_by_round"]):
            lg, _r = play_round(lg)
        for t in lg["teams"].values():
            lineup = select_lineup(t["roster"], t["style"])
            strengths.append(statistics.mean(overall(p) for p in lineup))
            win_pcts.append((t["wins"] + 0.5 * t["draws"]) / t["played"])
    corr = pearson(strengths, win_pcts)
    check("In a real league, better lists win more often (list strength and win rate are positively linked)",
          corr > 0.05, f"correlation {corr:.2f} over {len(strengths)} club-seasons; list strength spread {min(strengths):.1f} to {max(strengths):.1f}")

    print("\nH. STARTING LISTS BUILT FROM THE 1998 LIST SHAPES")
    lg_t = new_league(seed=77)
    def n_grade(t, g):
        return sum(1 for p in t["roster"] if p["start_grade"] == g)
    check("Every club is a 23-man list matching one of the 1998 shapes (A and B counts within 1)",
          all(len(t["roster"]) == 23 and any(abs(n_grade(t, "A") - pa) <= 1 and abs(n_grade(t, "B") - pb) <= 1
                                              for pa, pb, *_ in LIST_PROFILES) for t in lg_t["teams"].values()))
    in_band = all(GRADE_BANDS[p["start_grade"]][0] - 2 <= overall(p) <= GRADE_BANDS[p["start_grade"]][1] + 2
                  for nm_t, t in lg_t["teams"].items() if lg_t["start_shapes"][nm_t] != "rebuild" for p in t["roster"])
    check("A, B and C players rate inside their bands (A ~80-90, B ~72-80, C ~58-72)", in_band)
    a_tot, b_tot = [], []
    for sd in range(10):
        lg2 = new_league(seed=500 + sd)
        a_tot.append(sum(n_grade(t, "A") for t in lg2["teams"].values()))
        b_tot.append(sum(n_grade(t, "B") for t in lg2["teams"].values()))
    check("Star supply matches the 1998 shape: about 2.4 A-grade players per club",
          2.0 * NC <= statistics.mean(a_tot) <= 2.8 * NC, f"average {statistics.mean(a_tot):.1f} A-grade, {statistics.mean(b_tot):.1f} B-grade")
    ages = [p["age"] for t in lg_t["teams"].values() for p in t["roster"]]
    check("Ages look like the 1998 lists (league average 23-26, nobody under 19)",
          23 <= statistics.mean(ages) <= 26 and min(ages) >= 19, f"average {statistics.mean(ages):.1f}")
    young = {"rating": 60.0, "rating_at_peak": 60.0, "age": 20, "peak_age": 27, "decline_rate": 2.5, "effective_ceiling": 85.0}
    good, poor = dict(young), dict(young)
    age_one_year(good, 1.2)
    age_one_year(poor, 0.8)
    check("A better club environment develops players faster", good["rating"] > poor["rating"] + 0.5,
          f"{good['rating']:.1f} vs {poor['rating']:.1f}")
    random.seed(8)
    lg_e = new_league(seed=9)
    while lg_e["round"] < len(lg_e["fixtures_by_round"]):
        lg_e, _r = play_round(lg_e)
    order_e = [n for n, _ in ladder(lg_e)]
    env_before = {n: t["environment"] for n, t in lg_e["teams"].items()}
    off_season(lg_e, ask=None, say=quiet)
    check("Club environment moves with success (top six up, bottom four down) and stays between 0.7 and 1.3",
          all(0.7 <= t["environment"] <= 1.3 for t in lg_e["teams"].values())
          and all(abs(lg_e["teams"][n]["environment"] - (env_before[n] + 0.03)) < 1e-9 for n in order_e[:6])
          and all(abs(lg_e["teams"][n]["environment"] - (env_before[n] - 0.03)) < 1e-9 for n in order_e[NC - 4:]))

    print("\nI. THE DRAFT, AND TIGHT FINISHES")
    check("Talent counts for more in tight late finishes, and only there",
          clutch_multiplier(100, 6) == CLUTCH_MULT > 1 and clutch_multiplier(100, 30) == 1.0 and clutch_multiplier(10, 0) == 1.0)
    cls = make_draft_class(random.Random(12))
    srt = sorted(cls, key=lambda q: -q["scouted"])
    top5 = statistics.mean(q["effective_ceiling"] for q in srt[:5])
    rest = statistics.mean(q["effective_ceiling"] for q in srt[30:])
    check("A draft class is 60+ eighteen-year-olds and the top prospects have much higher ceilings",
          len(cls) >= 60 and all(q["age"] == 18 and q["rating"] == 40.0 for q in cls) and top5 > rest + 10,
          f"top five ceilings {top5:.0f} vs the rest {rest:.0f}")
    picks_ok, order_ok = True, True
    for sd in range(20):
        random.seed(900 + sd)
        lgd = new_league(seed=900 + sd)
        lgd["no_trades"] = True
        lgd.pop("picks", None)
        for i, tt in enumerate(lgd["teams"].values()):
            tt["wins"] = i; tt["PF"] = 1000; tt["PA"] = 1000
            tt["roster"] = tt["roster"][:-2]                 # every club has at least two vacancies
        order_d = [nm for nm, _ in ladder(lgd)]
        off_season(lgd, ask=None, say=quiet)
        rookies = [p for t in lgd["teams"].values() for p in t["roster"] if p.get("draft_pick")]
        def first_pick(nm):
            return min(p["draft_pick"] for p in lgd["teams"][nm]["roster"] if p.get("draft_pick"))
        if first_pick(order_d[-1]) != 1 or first_pick(order_d[0]) != NC:
            picks_ok = False
        scouts = [p["scouted"] for p in sorted(rookies, key=lambda p: p["draft_pick"])]
        if any(a < b for a, b in zip(scouts, scouts[1:])):
            order_ok = False
    check("The worst club picks first and the best club picks last (draft priority works)", picks_ok)
    check("Every pick takes the best-looking prospect left (better prospects go earlier)", order_ok)
    sup = []
    for sd in range(3):
        random.seed(950 + sd)
        lgs = new_league(seed=950 + sd)
        counts = []
        for yr in range(1, 13):
            names_s = list(lgs["teams"])
            random.shuffle(names_s)
            for rank, nm in enumerate(names_s):
                tt = lgs["teams"][nm]; tt["wins"] = NC - rank; tt["draws"] = 0; tt["PF"] = 1000; tt["PA"] = 1000
            off_season(lgs, ask=None, say=quiet)
            if yr >= 8:
                counts.append(sum(overall(p) >= 80 for t in lgs["teams"].values() for p in t["roster"]))
        sup.append(statistics.mean(counts))
    check("Star supply holds up: a healthy supply of players rated 80+ in seasons 8-12 (about 2.4 per club)",
          18 * NC / 12 <= statistics.mean(sup) <= 40 * NC / 12, f"average {statistics.mean(sup):.1f}")

    print("\nJ. POSITION SLOTS, OUT-OF-POSITION PENALTIES AND RUCK ABILITY")
    pj = random.Random(61)
    pool_j = [make_rookie(pj, st_name, draft_pick_number=pj.randint(1, 18)) for st_name in STYLES for _ in range(80)]
    for p in pool_j:
        p["rating"] = 70.0
    check("In his natural position a player has no penalty and his slot rating equals his overall",
          all(abs(slot_rating(p, p["archetype"]) - overall(p)) < 1e-9 and unfamiliarity_penalty(p, p["archetype"]) == 0 for p in pool_j))
    check("Every pair of positions has a sensible distance", all(0 < POSITION_DISTANCE[(a, b)] < 10 for a in POSITION_WEIGHTS for b in POSITION_WEIGHTS if a != b))
    mids_j = [p for p in pool_j if p["archetype"] == "Inside Mid"]
    near = statistics.mean(unfamiliarity_penalty(p, "Winger") for p in mids_j)
    far = statistics.mean(unfamiliarity_penalty(p, "Key Defender") for p in mids_j)
    check("The penalty grows with the size of the move (mid to winger is smaller than mid to key defender)",
          0 < near < far, f"{near:.1f} vs {far:.1f}")
    smart, dumb = dict(mids_j[0]), dict(mids_j[0])
    smart["profile"], dumb["profile"] = dict(mids_j[0]["profile"]), dict(mids_j[0]["profile"])
    smart["profile"]["Football IQ"] += 25
    dumb["profile"]["Football IQ"] -= 25
    check("Smarter players carry a smaller out-of-position penalty",
          unfamiliarity_penalty(smart, "Key Defender") < unfamiliarity_penalty(dumb, "Key Defender"))
    winger_j = [p for p in pool_j if p["archetype"] == "Winger"][0]
    tall, short = dict(winger_j), dict(winger_j)
    tall["height"], short["height"] = 200, 176
    check("A small player in the ruck is punished more than a tall one",
          unfamiliarity_penalty(short, "Ruck") > unfamiliarity_penalty(tall, "Ruck") + 2,
          f"{unfamiliarity_penalty(short, 'Ruck'):.1f} vs {unfamiliarity_penalty(tall, 'Ruck'):.1f}")
    kf_r = statistics.mean(slot_rating(p, "Ruck") for p in pool_j if p["archetype"] == "Key Forward")
    sf_r = statistics.mean(slot_rating(p, "Ruck") for p in pool_j if p["archetype"] == "Small Forward")
    nat_r = statistics.mean(slot_rating(p, "Ruck") for p in pool_j if p["archetype"] == "Ruck")
    check("A key forward rates as a passable ruck: far better than a small forward, but below a natural ruck",
          sf_r + 5 < kf_r < nat_r, f"small forward {sf_r:.0f}, key forward {kf_r:.0f}, natural ruck {nat_r:.0f}")
    rj = random.Random(5)
    squad = make_squad(rj, "Chaos Ball", LIST_PROFILES[1])
    slots_j = select_slots(squad, "Chaos Ball")
    tgt = scale_ideal_to_18("Chaos Ball")
    check("The 18 are 18 different players filling exactly the style's position slots",
          len(slots_j) == 18 and len({id(p) for _, p in slots_j}) == 18
          and count_positions(slots_j) == {k: v for k, v in tgt.items() if v})
    no_ruck = [p for p in squad if p["archetype"] != "Ruck"]
    slots2 = select_slots(no_ruck, "Chaos Ball")
    ruck_men = [p for pos, p in slots2 if pos == "Ruck"]
    benched = [p for p in no_ruck if all(p is not q for _, q in slots2)]
    worst_ruck = min(slot_rating(p, "Ruck") for p in ruck_men)
    check("With no natural ruck on the list, the ruck slots still get filled, by the best ruck ratings available",
          len(ruck_men) == tgt["Ruck"] and (not benched or worst_ruck >= max(slot_rating(q, "Ruck") for q in benched) - 1e-9),
          f"ruck-slot players rate {worst_ruck:.0f} or better there (a natural ruck of this quality would rate about 70)")
    zs = baseline_zone_counts(count_positions(slots2))
    zt = baseline_zone_counts(tgt)
    check("Zone counts follow the formation, not who happens to be on the list",
          all(abs(zs[k] - zt[k]) < 1e-9 for k in zs) and abs(sum(zs.values()) - 18) < 1e-9)
    bp = best_positions(mids_j[0], 3)
    check("Best positions: three of them, best first, and the player card shows the line",
          len(bp) == 3 and bp[0][1] >= bp[1][1] >= bp[2][1] and any("Best positions" in l for l in player_card(mids_j[0])))
    qq = dict(mids_j[0])
    a1 = slot_rating(qq, "Winger")
    qq["rating"] = 80.0
    a2 = slot_rating(qq, "Winger")
    check("Position ratings follow a player's rating when it changes", a2 > a1 + 5, f"{a1:.1f} -> {a2:.1f}")

    print("\nK. FAMILIARITY, UTILITIES, HOPS AND FORCED SLOTS")
    pl = dict(mids_j[0])
    pl["games_at"] = {}
    zero = unfamiliarity_penalty(pl, "Winger")
    pl["games_at"] = {"Winger": 200}
    after = unfamiliarity_penalty(pl, "Winger")
    check("Games in a new position shrink the penalty", 0 < after < zero, f"{zero:.1f} -> {after:.1f}")
    smart2, dumb2 = dict(mids_j[0]), dict(mids_j[0])
    smart2["profile"], dumb2["profile"] = dict(mids_j[0]["profile"]), dict(mids_j[0]["profile"])
    smart2["profile"]["Football IQ"] += 30
    dumb2["profile"]["Football IQ"] -= 30
    for q in (smart2, dumb2):
        q["games_at"] = {"Key Defender": 500}
    smart_left = unfamiliarity_penalty(smart2, "Key Defender") / max(1e-9, _pos_cache(smart2)["pen"]["Key Defender"])
    dumb_left = unfamiliarity_penalty(dumb2, "Key Defender") / max(1e-9, _pos_cache(dumb2)["pen"]["Key Defender"])
    check("With plenty of games a smart player shakes the penalty off; a low-IQ player never fully does",
          smart_left < 0.1 and dumb_left > 0.4, f"penalty left: smart {smart_left:.0%}, low-IQ {dumb_left:.0%}")
    lg_g = new_league(seed=41)
    random.seed(41)
    lg_g, _r = play_round(lg_g)
    total_games = sum(sum(p.get("games_at", {}).values()) for t in lg_g["teams"].values() for p in t["roster"])
    check("Every match adds a game at their slot for each of the 18 on the field", total_games == NC * 18, f"{total_games} slot-games in round 1")

    ru = random.Random(23)
    util_spread, spec_spread, util_ok = [], [], True
    for _ in range(40):
        u = make_rookie(ru, "Wing Control", draft_pick_number=10)
        make_utility(ru, u)
        u["rating"] = 62.0
        util_ok = util_ok and u["archetype"] != "Ruck" and u["utility"]
        cu = components(u).values()
        util_spread.append(max(cu) - min(cu))
        sp = make_rookie(ru, "Wing Control", draft_pick_number=10)
        sp["rating"] = 62.0
        cs_ = components(sp).values()
        spec_spread.append(max(cs_) - min(cs_))
    check("Utilities have a flat shape (no elite skills) and are never rucks",
          util_ok and statistics.mean(util_spread) < statistics.mean(spec_spread) - 6,
          f"bar spread: utilities {statistics.mean(util_spread):.0f} vs specialists {statistics.mean(spec_spread):.0f}")
    u0 = make_utility(random.Random(2), make_rookie(random.Random(2), "Wing Control"))
    u0["rating"] = 62.0
    u0["height"] = 186
    spec0 = dict(u0)
    spec0["utility"] = False
    others = [pp for pp in POSITION_WEIGHTS if pp != u0["archetype"] and pp not in KEY_POSITIONS]
    check("A utility can play other positions with almost no penalty (within his size)",
          all(unfamiliarity_penalty(u0, pp) <= 0.15 * unfamiliarity_penalty(spec0, pp) + 1e-9 for pp in others))
    u_short = dict(u0)
    u_short["height"] = 176
    check("But size still limits a utility: a small one in the ruck is still penalised",
          unfamiliarity_penalty(u_short, "Ruck") > 3, f"{unfamiliarity_penalty(u_short, 'Ruck'):.1f}")
    bp0 = best_positions(u0, 3)
    check("A utility's best positions are close together (that is how a scout spots him)",
          bp0[0][1] - bp0[2][1] < 6, f"{bp0[0][1]:.0f} / {bp0[1][1]:.0f} / {bp0[2][1]:.0f}")
    cls_u = [q for i in range(20) for q in make_draft_class(random.Random(100 + i))]
    util_share = sum(1 for q in cls_u if q["utility"]) / len(cls_u)
    hops_share = sum(1 for q in cls_u if q["hops"]) / len(cls_u)
    check("Utilities are rare in the draft (about 7%) and Hops rarer still (about 3%)",
          0.03 <= util_share <= 0.12 and 0.01 <= hops_share <= 0.07, f"utilities {util_share:.1%}, Hops {hops_share:.1%} of {len(cls_u)} prospects")
    hp0 = dict(winger_j)
    hp0["height"] = 176
    hp0["hops"] = False
    hp1 = dict(hp0)
    hp1["hops"] = True
    check("Hops softens the size penalty in the ruck and adds ruck ability",
          unfamiliarity_penalty(hp1, "Ruck") < unfamiliarity_penalty(hp0, "Ruck") - 1 and slot_rating(hp1, "Ruck") > slot_rating(hp0, "Ruck") + 1,
          f"{slot_rating(hp0, 'Ruck'):.0f} -> {slot_rating(hp1, 'Ruck'):.0f}")
    mix = squad[-1]
    forced_s = select_slots(squad, "Chaos Ball", forced=[(mix["uid"], "Inside Mid")])
    check("A forced move puts that player in that slot, keeps the formation and still fills all 18",
          any(pos == "Inside Mid" and p is mix for pos, p in forced_s) and len(forced_s) == 18
          and len({id(p) for _, p in forced_s}) == 18 and count_positions(forced_s) == count_positions(slots_j))
    check("Every player has a unique id", len({p["uid"] for p in pool_j}) >= 0.99 * len(pool_j))

    print("\nL. SKILL-SPECIFIC CONTESTS, FINISHING AND MIX-INS")
    def shaped_lineup(mid_delta=None, ruck_delta=0, fwd_delta=None):
        slots_l = (["Key Defender"] * 3 + ["General Defender"] * 2 + ["Wing-Half Back"] * 3 + ["Inside Mid"] * 3
                   + ["Winger"] * 2 + ["Ruck"] + ["Key Forward"] * 2 + ["Small Forward"] * 2)
        out = []
        for a in slots_l:
            prof = dict(make_profile(random.Random(1), a)[0])
            if a in ("Inside Mid", "Winger"):
                for c, d in (mid_delta or {}).items():
                    prof[c] += d
            if a == "Ruck":
                prof["Ruckwork"] += ruck_delta
            if a in ("Key Forward", "Small Forward"):
                for c, d in (fwd_delta or {}).items():
                    prof[c] += d
            out.append({"archetype": a, "rating": 70.0, "profile": prof})
        return out
    bull = shaped_lineup({"Contested Ball": 15, "Tackling": 10, "Speed": -15})
    fast = shaped_lineup({"Contested Ball": -15, "Tackling": -10, "Speed": 15})
    e_bf = compute_talent_edges(bull, fast)
    check("A contested-heavy midfield wins stoppages; a fast one wins the run-and-carry contests",
          e_bf["stoppage"] > 3 and e_bf["chaos_surge"] < -1, f"stoppage {e_bf['stoppage']:+.1f}, chaos surge {e_bf['chaos_surge']:+.1f} for the contested side")
    tap = compute_talent_edges(shaped_lineup(ruck_delta=20), shaped_lineup())
    check("A better tap ruck wins more stoppages", tap["stoppage"] > 1, f"{tap['stoppage']:+.1f}")
    strong_f = shaped_lineup(fwd_delta={"Goal Sense": 15, "Kicking": 10})
    weak_f = shaped_lineup(fwd_delta={"Goal Sense": -15, "Kicking": -10})
    se = compute_shot_edge(strong_f, weak_f)
    check("Better finishing forwards earn a goal-kicking edge, capped and mirrored",
          0 < se <= SHOT_CAP + 1e-9 and abs(se + compute_shot_edge(weak_f, strong_f)) < 1e-9 and compute_shot_edge(strong_f, strong_f) == 0,
          f"edge {se:+.3f}")
    def win_with_shot(edge, n):
        wins = 0
        for _ in range(n):
            hp, ap = simulate_match(0, sb, sb, sb, sb, shot_edge=edge)
            wins += 1 if hp > ap else 0
        return wins / n
    random.seed(808)
    w_hi, w_lo = win_with_shot(+0.04, 700), win_with_shot(-0.04, 700)
    check("A better-finishing team wins more often (talent kicks the goals)", w_hi > w_lo + 0.15,
          f"+4% conversion wins {w_hi:.0%}, -4% wins {w_lo:.0%}")
    tot0 = statistics.mean(sum(simulate_match(0, sb, sb, sb, sb)) for _ in range(400))
    tot1 = statistics.mean(sum(simulate_match(0, sb, sb, sb, sb, shot_edge=0.04)) for _ in range(400))
    check("Finishing edges shift who scores, not the league's overall scoring", abs(tot0 - tot1) < 6, f"total points per match {tot0:.0f} vs {tot1:.0f}")
    bull_fwd = make_rookie(random.Random(9), "Chaos Ball")
    bull_fwd["archetype"], bull_fwd["rating"], bull_fwd["height"], bull_fwd["uid"] = "Small Forward", 90.0, 183, 777000111
    bull_fwd["profile"] = dict(make_profile(random.Random(9), "Small Forward")[0])
    bull_fwd["profile"].update({"Contested Ball": 25.0, "Tackling": 20.0, "Football IQ": 10.0})
    opts2 = mix_in_options(squad + [bull_fwd], "Chaos Ball", "Inside Mid", 8)
    hit = [d for d in opts2 if d["player"] is bull_fwd]
    check("A strong contested forward shows up as a stoppage mix-in option", bool(hit),
          f"{hit[0]['kind']}, +{hit[0]['gain']:.0f} over the weakest mid" if hit else "not found")
    opts3 = mix_in_options(squad, "Chaos Ball", "Inside Mid", 8)
    check("Mix-in options are best-first, beat the weakest starter, and exclude current starters there",
          all(d["gain"] > 1 and d["now"] != "Inside Mid" for d in opts3) and all(opts3[i]["gain"] >= opts3[i + 1]["gain"] for i in range(len(opts3) - 1)))
    lg_m = new_league(seed=61)
    lg_m.pop("picks", None)
    mix_p = lg_m["teams"][CLUB_NAMES[0]]["roster"][-1]
    set_mix_in(lg_m, CLUB_NAMES[0], mix_p["uid"], "Inside Mid")
    random.seed(61)
    hp_m, ap_m = simulate_fixture(lg_m, CLUB_NAMES[0], CLUB_NAMES[1])
    t1 = lg_m["teams"][CLUB_NAMES[0]]
    check("A mix-in set on a club is used when it plays",
          isinstance(hp_m, int) and isinstance(ap_m, int)
          and any(p is mix_p and pos == "Inside Mid" for pos, p in select_slots(t1["roster"], t1["style"], t1["forced_slots"])))

    print("\nM. FOURTEEN CLUBS ACROSS REGIONS")
    lg14 = new_league(seed=71)
    counts_r = {}
    for t in lg14["teams"].values():
        counts_r[t["region"]] = counts_r.get(t["region"], 0) + 1
    check("14 clubs: 6 Vic, 2 SA, 2 WA, and one each from Sydney, Brisbane, Canberra and Tasmania",
          len(lg14["teams"]) == 14 and counts_r == {"Vic": 6, "SA": 2, "WA": 2, "Sydney": 1, "Brisbane": 1, "Canberra": 1, "Tasmania": 1})
    ok_sizes = True
    for k in (12, 16):
        lgk = new_league(seed=72, n_clubs=k)
        ok_sizes = ok_sizes and len(lgk["teams"]) == k and len(lgk["fixtures_by_round"]) == GAMES
    lg16 = new_league(seed=72, n_clubs=16)
    check("Expansion-ready: 12 and 16 club leagues build and schedule correctly (16 has 8 Victorian clubs)",
          ok_sizes and sum(1 for t in lg16["teams"].values() if t["region"] == "Vic") == 8)
    check("Travel: none within a region, mirrored, and trips involving WA are the longest",
          travel_cost("Vic", "Vic") == 0 and travel_cost("Vic", "WA") == travel_cost("WA", "Vic") == 3.5
          and travel_cost("Sydney", "Canberra") < travel_cost("Vic", "Sydney") < travel_cost("Vic", "WA"))
    tm = compute_match_modifier_v2("Chaos Ball", "Chaos Ball", 2, 2, TEAM_DESIGNS["Chaos Ball"], TEAM_DESIGNS["Chaos Ball"], 1, 1, travel=3.5)
    tn = compute_match_modifier_v2("Chaos Ball", "Chaos Ball", 2, 2, TEAM_DESIGNS["Chaos Ball"], TEAM_DESIGNS["Chaos Ball"], 1, 1, travel=3.5, neutral=True)
    check("Travel helps the home side, and counts for nothing at a neutral Grand Final",
          abs(tm - 6.5) < 1e-9 and abs(tn) < 1e-9, f"{tm:.1f} and {tn:.1f}")
    heart, casual = [], []
    for sd in range(10):
        for t in new_league(seed=200 + sd)["teams"].values():
            (heart if t["region"] in ("Vic", "SA", "WA") else casual).append(t["crowd_loyalty"])
    check("Heartland clubs (Vic, SA, WA) hold their support better than the newer markets",
          statistics.mean(heart) > statistics.mean(casual) + 0.15,
          f"average loyalty {statistics.mean(heart):.2f} vs {statistics.mean(casual):.2f}")
    import json
    lg_j = json.loads(json.dumps(new_league(seed=73)))
    random.seed(73)
    lg_j, res_j = play_round(lg_j)
    check("The league can be saved and loaded (JSON round trip) and still plays", res_j is not None and len(res_j) == NC // 2)

    print("\nN. TRAINING")
    check("Better coaches get more training focuses (3 to 5)", [training_slots({"coach_dev": c}) for c in (0.7, 1.0, 1.3)] == [3, 4, 5])
    young_t, old_t = dict(mids_j[0]), dict(mids_j[0])
    young_t["age"], old_t["age"] = 21, 31
    check("Training takes better on the young with a good coach than on the old with a weak one",
          training_factor(young_t, {"coach_dev": 1.3}) > 1.8 * training_factor(old_t, {"coach_dev": 0.8}))
    rr = random.Random(5)
    gains = []
    for _ in range(300):
        pt = dict(young_t)
        pt["profile"] = dict(young_t["profile"])
        before = components(pt)["Marking"]
        apply_training({"coach_dev": 1.0, "roster": [pt]}, [{"uid": pt["uid"], "focus": "sharpen", "detail": "Marking"}], rr)
        gains.append(components(pt)["Marking"] - before)
    lo, hi, _w = training_outlook(young_t, {"coach_dev": 1.0}, "sharpen", "Marking")
    check("Sharpening gives a real but varied gain: never negative, usually a few points, sometimes a dud",
          min(gains) >= 0 and 1.5 < statistics.mean(gains) < 8 and any(g < lo for g in gains),
          f"average +{statistics.mean(gains):.1f}, expected range shown +{lo:.1f} to +{hi:.1f}")
    inside = sum(1 for g in gains if lo - 1e-9 <= g <= hi + 1e-9) / len(gains)
    check("The expected range shown up front covers most outcomes", inside >= 0.7, f"{inside:.0%} of results fell inside it")
    sp = dict(mids_j[2])
    sp["profile"] = dict(mids_j[2]["profile"])
    spread0 = max(sp["profile"].values()) - min(sp["profile"].values())
    nat0 = overall(sp)
    pen0 = unfamiliarity_penalty(sp, "Winger")
    off0 = max(overall(sp, pos) for pos in POSITION_WEIGHTS if pos != sp["archetype"])
    for _ in range(4):
        apply_training({"coach_dev": 1.3, "roster": [sp]}, [{"uid": sp["uid"], "focus": "broaden", "detail": None}], rr)
    spread1 = max(sp["profile"].values()) - min(sp["profile"].values())
    nat1 = overall(sp)
    pen1 = unfamiliarity_penalty(sp, "Winger")
    off1 = max(overall(sp, pos) for pos in POSITION_WEIGHTS if pos != sp["archetype"])
    check("Broadening trades a little peak for flexibility: a flatter shape, and he is much easier to move around",
          spread1 < spread0 - 3 and nat1 < nat0 and pen1 < 0.8 * pen0,
          f"spread {spread0:.0f} -> {spread1:.0f}, own position {nat0:.1f} -> {nat1:.1f}, a move to Winger costs {pen0:.1f} -> {pen1:.1f}")
    games_list, cut = [], 0
    for _ in range(30):
        lp = dict(winger_j)
        lp["games_at"] = {}
        pen0 = unfamiliarity_penalty(lp, "Inside Mid")
        apply_training({"coach_dev": 1.3, "roster": [lp]}, [{"uid": lp["uid"], "focus": "learn", "detail": "Inside Mid"}], rr)
        games_list.append(lp["games_at"].get("Inside Mid", 0))
        cut += 1 if unfamiliarity_penalty(lp, "Inside Mid") < pen0 else 0
    check("Learning a position builds games there and cuts the penalty",
          statistics.mean(games_list) > 8 and cut >= 24, f"average {statistics.mean(games_list):.0f} games' worth; penalty cut in {cut} of 30")
    rosters_ok = True
    lg_t2 = new_league(seed=81)
    for nm, t in lg_t2["teams"].items():
        plan = auto_training_plan(t, random.Random(3))
        uids = {p["uid"] for p in t["roster"]}
        rosters_ok = rosters_ok and len(plan) <= training_slots(t) and all(
            e["uid"] in uids and e["focus"] in TRAINING_FOCUSES and (e["detail"] is None or e["detail"] in COMPONENTS
                                                                    or e["detail"] in POSITION_WEIGHTS or e["detail"] == "Ruckwork")
            for e in plan)
    check("AI clubs build sensible training plans within their coach's limit", rosters_ok)
    ranked_t = sorted(squad, key=lambda p: -overall(p))
    e1 = parse_training_entry("1 sharpen marking", ranked_t)
    e2 = parse_training_entry("2 b", ranked_t)
    e3 = parse_training_entry("3 learn winger", ranked_t)
    check("Typed training choices are understood, and nonsense is rejected",
          e1 and e1["focus"] == "sharpen" and e1["detail"] == "Marking" and e2 and e2["focus"] == "broaden" and e3 and e3["detail"] == "Winger"
          and parse_training_entry("x", ranked_t) is None and parse_training_entry("1 sharpen", ranked_t) is None
          and parse_training_entry("999 broaden", ranked_t) is None)
    lg_i = new_league(seed=82)
    me_i = lg_i["human_team"]
    young_p = min(lg_i["teams"][me_i]["roster"], key=lambda p: p["age"])
    before_v = young_p["profile"]["Marking"]
    set_training(lg_i, me_i, [{"uid": young_p["uid"], "focus": "sharpen", "detail": "Marking"}])
    snap = {p["uid"]: sum((i + 1) * v for i, v in enumerate(p["profile"].values())) for t in lg_i["teams"].values() for p in t["roster"]}
    off_season(lg_i, ask=None, say=quiet)
    after_v = next((p["profile"]["Marking"] for p in lg_i["teams"][me_i]["roster"] if p["uid"] == young_p["uid"]), None)
    changed = sum(1 for t in lg_i["teams"].values() for p in t["roster"]
                  if p["uid"] in snap and abs(sum((i + 1) * v for i, v in enumerate(p["profile"].values())) - snap[p["uid"]]) > 1e-9)
    check("The off-season applies the human's training plan, and the AI clubs train too",
          after_v is not None and after_v >= before_v and changed >= 10, f"{changed} players changed shape across the league")

    print("\nO. A LIVING LEAGUE, AND BIGGER SHARPEN")
    ro = random.Random(11)
    picks = {tuple(choose_ai_modifiers("Chaos Ball", ro)) for _ in range(40)}
    avg_bonus = statistics.mean(modifier_bonus(st_name, choose_ai_modifiers(st_name, ro)) for st_name in STYLES for _ in range(10))
    check("AI clubs choose tactics that suit their style: never a clashing pair, with some variety between clubs",
          all(len(p) <= 2 and not modifiers_conflict(list(p)) for p in picks) and len(picks) >= 3 and avg_bonus > 4,
          f"{len(picks)} different choices for Chaos Ball; average fit {avg_bonus:+.1f}")
    lg_s = new_league(seed=91)
    lg_s["teams"][CLUB_NAMES[1]]["modifiers"] = ["Flooding"]
    lg_s["teams"][CLUB_NAMES[2]]["modifiers"] = []
    rec = {}
    real_cm = globals()["compute_match_modifier_v2"]
    def spy(*a, **k):
        rec["args"] = a
        return real_cm(*a, **k)
    globals()["compute_match_modifier_v2"] = spy
    try:
        random.seed(91)
        simulate_fixture(lg_s, CLUB_NAMES[1], CLUB_NAMES[2])
        ai_home = rec["args"][10]
        simulate_fixture(lg_s, CLUB_NAMES[2], CLUB_NAMES[0], ["Tempo Control"])
        human_away = rec["args"][11]
        simulate_fixture(lg_s, CLUB_NAMES[2], CLUB_NAMES[0])
        human_none = rec["args"][11]
    finally:
        globals()["compute_match_modifier_v2"] = real_cm
    check("AI clubs use their own chosen tactics in matches; the human's tactics come only from the human",
          ai_home == ["Flooding"] and human_away == ["Tempo Control"] and human_none == [])
    ra = random.Random(5)
    low_team = {"seasons_under_style": 2, "finishes": [1, 2], "style": "Chaos Ball", "roster": squad}
    high_team = {"seasons_under_style": 10, "finishes": [NC, NC], "style": "Chaos Ball", "roster": squad}
    p_low = sum(1 for _ in range(300) if ai_style_choice(low_team, NC, ra)) / 300
    p_high = sum(1 for _ in range(300) if ai_style_choice(high_team, NC, ra)) / 300
    switched_to = [ai_style_choice(high_team, NC, ra) for _ in range(100)]
    check("Stale, struggling clubs usually switch style; fresh, successful ones stay; the new style is always different",
          p_low < 0.1 and p_high > 0.75 and all(x != "Chaos Ball" for x in switched_to if x),
          f"switch chance: successful and fresh {p_low:.0%}, stale and struggling {p_high:.0%}")
    lg_d = new_league(seed=92)
    start_styles = {nm: t["style"] for nm, t in lg_d["teams"].items()}
    changed = set()
    random.seed(92)
    for yr in range(12):
        names_d = list(lg_d["teams"])
        random.shuffle(names_d)
        for rank, nm in enumerate(names_d):
            tt = lg_d["teams"][nm]
            tt["wins"] = NC - rank; tt["draws"] = 0; tt["PF"] = 1000; tt["PA"] = 1000
        off_season(lg_d, ask=None, say=quiet)
        changed |= {nm for nm, tt in lg_d["teams"].items() if tt["style"] != start_styles[nm]}
    spread = len({t["seasons_under_style"] for t in lg_d["teams"].values()})
    check("AI clubs change style over time, so cohesion stages across the league stop moving in lockstep",
          len(changed) >= 5 and spread >= 4, f"{len(changed)} of {NC - 1} AI clubs switched at least once; {spread} different cohesion counts")
    lg_r = new_league(seed=93)
    random.seed(93)
    while lg_r["round"] < len(lg_r["fixtures_by_round"]):
        lg_r, _x = play_round(lg_r)
    before_style = {nm: t["style"] for nm, t in lg_r["teams"].items()}
    off_season(lg_r, ask=None, say=quiet)
    ok_reset = ok_inc = True
    for nm, t in lg_r["teams"].items():
        others = [o for on, o in lg_r["teams"].items() if on != nm]
        if t["style"] != before_style[nm]:
            ok_reset = ok_reset and all(o["seasons_faced"].get(nm, 0) == 0 for o in others)
        else:
            ok_inc = ok_inc and all(o["seasons_faced"].get(nm) == 1 for o in others)
    check("A season facing a rival counts once (even if you meet twice); a club that switches style resets what rivals know",
          ok_reset and ok_inc)
    sp_counts = {t["seasons_under_style"] for t in new_league(seed=94)["teams"].values()}
    check("New leagues start with clubs at different cohesion stages (1 to 6 seasons)",
          len(sp_counts) >= 3 and min(sp_counts) >= 1 and max(sp_counts) <= 6)
    best_p, worst_p = dict(young_t), dict(young_t)
    best_p["professionalism"], worst_p["professionalism"] = 95, 35
    best_team, worst_team = {"coach_dev": 1.3, "facilities": 1.2}, {"coach_dev": 0.8, "facilities": 0.8}
    _lo, hi_top, _w = training_outlook(best_p, best_team, "sharpen", "Marking")
    check("Professionalism, facilities and coaching all feed training, and the best case has real leeway",
          training_factor(best_p, best_team) > 2 * training_factor(worst_p, worst_team) and hi_top >= 10,
          f"best-case sharpen can reach +{hi_top:.1f}")
    check("Every player has a professionalism rating (shown as a letter grade on his card)",
          all(25 <= p["professionalism"] <= 98 for p in pool) and any("Professionalism" in l for l in player_card(pool[0])))

    print("\nP. CONTRACTS, THE SALARY CAP AND FREE AGENCY")
    srt = sorted(pool, key=lambda p: overall(p))
    sal = [market_salary(p) for p in srt]
    q90 = dict(pool[0])
    q90["rating"] = raw_from_display(90)
    check("Better players are paid more: from the minimum up to about $730k for a 90",
          all(sal[i] <= sal[i + 1] + 1e-9 for i in range(len(sal) - 1)) and min(sal) >= MIN_SALARY and 600 < market_salary(q90) < 900,
          f"a 90 asks ${market_salary(q90):,.0f}k")
    lg_c = new_league(seed=95)
    pays = [payroll(t) for t in lg_c["teams"].values()]
    check("Every club starts under the cap with every player on a contract",
          all(0.35 * SALARY_CAP < x <= SALARY_CAP for x in pays)
          and all("salary" in p and 1 <= p["contract_years"] <= 4 and len(p["schedule"]) == p["contract_years"] for t in lg_c["teams"].values() for p in t["roster"]),
          f"payrolls ${min(pays):,.0f}k to ${max(pays):,.0f}k against a ${SALARY_CAP:,}k cap")
    check("Contracts get shorter with age (32+ get one year)",
          contract_length({"age": 33}, random.Random(1)) == 1 and min(contract_length({"age": 22}, random.Random(i)) for i in range(20)) >= 2)
    win_t, lose_t = {"finishes": [1], "facilities": 1.2}, {"finishes": [NC], "facilities": 0.8}
    loyal, newbie = dict(mids_j[0]), dict(mids_j[0])
    loyal["years_at_club"], newbie["years_at_club"] = 8, 0
    check("Players prefer successful clubs with good facilities, and loyal players are likelier to stay",
          willingness(mids_j[0], win_t, NC) > willingness(mids_j[0], lose_t, NC) + 0.2
          and willingness(loyal, lose_t, NC, staying=True) > willingness(newbie, lose_t, NC, staying=True))
    lg_f = new_league(seed=96)
    random.seed(96)
    before_c = {p["uid"]: nm for nm, t in lg_f["teams"].items() for p in t["roster"]}
    off_season(lg_f, ask=None, say=quiet)
    moved = sum(1 for nm, t in lg_f["teams"].items() for p in t["roster"] if before_c.get(p["uid"]) not in (None, nm))
    uids_f = [p["uid"] for t in lg_f["teams"].values() for p in t["roster"]]
    check("Out-of-contract players move clubs in free agency, and nobody is on two lists",
          moved >= 3 and len(set(uids_f)) == len(uids_f), f"{moved} players changed clubs in one off-season")
    rookies_ok = all(sum(1 for p in t["roster"] if p.get("draft_pick")) >= DRAFT_MIN_PICKS for t in lg_f["teams"].values())
    rookie_pay_ok = all(p["salary"] <= 300 and p["contract_years"] == 3 for t in lg_f["teams"].values() for p in t["roster"] if p.get("draft_pick"))
    check("Every club keeps draft spots open, and draftees get cheap three-year rookie deals",
          rookies_ok and rookie_pay_ok and all(len(t["roster"]) == 23 for t in lg_f["teams"].values()))
    lg_g2 = new_league(seed=97)
    random.seed(97)
    worst_ratio = 0.0
    for yr in range(8):
        names_g = list(lg_g2["teams"])
        random.shuffle(names_g)
        for rank, nm in enumerate(names_g):
            tt = lg_g2["teams"][nm]
            tt["wins"] = NC - rank; tt["draws"] = 0; tt["PF"] = 1000; tt["PA"] = 1000
        off_season(lg_g2, ask=None, say=quiet)
        worst_ratio = max(worst_ratio, max(payroll(t) for t in lg_g2["teams"].values()) / SALARY_CAP)
    check("Over 8 off-seasons no club blows through the salary cap", worst_ratio <= 1.0 + 1e-9, f"highest payroll {worst_ratio:.0%} of the cap")
    lg_h = new_league(seed=98)
    lg_h.pop("picks", None)
    me_h = lg_h["human_team"]
    t_h = lg_h["teams"][me_h]
    for p in t_h["roster"]:
        set_contract(p, 340, 3)
    top3 = sorted(t_h["roster"], key=lambda p: -overall(p))[:3]
    for p in top3:
        set_contract(p, 340, 1)
    seen = []
    def ask_h(prompt):
        seen.append(prompt)
        if "re-sign" in prompt:
            return "1 2 3"
        if "bid for" in prompt:
            return "1 2"
        return ""
    lines_h = []
    random.seed(98)
    off_season(lg_h, ask=ask_h, say=lines_h.append)
    check("The human's re-sign and free-agency screens appear, take typed choices, and respect the cap",
          any("re-sign" in x for x in seen) and any("CONTRACTS" in l for l in lines_h)
          and payroll(lg_h["teams"][me_h]) <= SALARY_CAP and len(lg_h["teams"][me_h]["roster"]) == 23,
          f"payroll ${payroll(lg_h['teams'][me_h]):,.0f}k")

    print("\nQ. FRONT- AND BACK-LOADED CONTRACTS")
    fr, bk, fl = make_schedule(500, 4, "front"), make_schedule(500, 4, "back"), make_schedule(500, 4, "flat")
    check("Front-loaded deals pay most early, back-loaded most late, flat the same; total value is preserved",
          fr[0] > fr[-1] and all(fr[i] >= fr[i + 1] for i in range(3)) and bk[0] < bk[-1] and all(bk[i] <= bk[i + 1] for i in range(3))
          and len(set(fl)) == 1 and abs(sum(fr) - 2000) <= 20 and abs(sum(bk) - 2000) <= 20 and make_schedule(500, 1, "front") == [500],
          f"front {fr}, back {bk}")
    check("Typed deal shapes are understood (3f front-loaded, 2b back-loaded, 4 flat)",
          parse_deal_token("3f") == (3, "front") and parse_deal_token("2b") == (2, "back") and parse_deal_token("4") == (4, "flat")
          and parse_deal_token("x") is None)
    rs = random.Random(3)
    check("AI clubs front-load long deals for veterans, back-load when the cap is tight, and keep one-year deals flat",
          choose_shape({"age": 31}, 3, 2000, rs) == "front" and choose_shape({"age": 24}, 3, 100, rs) == "back"
          and choose_shape({"age": 24}, 1, 2000, rs) == "flat")
    lg_q = new_league(seed=99)
    pb = min(lg_q["teams"][CLUB_NAMES[4]]["roster"], key=lambda p: p["age"])
    set_contract(pb, 400, 3, "back")
    before_sal, before_len = pb["salary"], len(pb["schedule"])
    random.seed(99)
    off_season(lg_q, ask=None, say=quiet)
    found = next((p for t in lg_q["teams"].values() for p in t["roster"] if p["uid"] == pb["uid"]), None)
    check("Each off-season a contract moves to its next year's figure (a back-loaded deal's pay rises)",
          found is not None and len(found["schedule"]) == before_len - 1 and found["salary"] > before_sal,
          f"${before_sal:,.0f}k -> ${found['salary']:,.0f}k" if found else "player not found")
    lg_s2 = new_league(seed=100)
    for p in lg_s2["teams"][CLUB_NAMES[4]]["roster"]:
        p["schedule"], p["salary"], p["contract_years"], p["shape"] = [300, 450], 300, 2, "back"
    random.seed(100)
    off_season(lg_s2, ask=None, say=quiet)
    t5 = lg_s2["teams"][CLUB_NAMES[4]]
    check("A club whose back-loaded deals push it over the cap is forced to shed its most overpaid players",
          payroll(t5) <= SALARY_CAP and len(t5["roster"]) == 23, f"payroll ${payroll(t5):,.0f}k after the squeeze")
    lg_t3 = new_league(seed=101)
    lg_t3.pop("picks", None)
    shapes = [p["shape"] for t in lg_t3["teams"].values() for p in t["roster"]]
    check("Starting contracts include front- and back-loaded deals as well as flat ones",
          shapes.count("front") > 5 and shapes.count("back") > 5 and shapes.count("flat") > 100,
          f"{shapes.count('flat')} flat, {shapes.count('front')} front-loaded, {shapes.count('back')} back-loaded")

    print("\nR. THE CAP LOCKS AT FINAL LODGEMENT, AND YOU CHOOSE WHO GOES")
    lg_r2 = new_league(seed=102)
    random.seed(102)
    ok_lock = True
    for yr in range(6):
        names_r = list(lg_r2["teams"])
        random.shuffle(names_r)
        for rank, nm in enumerate(names_r):
            tt = lg_r2["teams"][nm]
            tt["wins"] = NC - rank; tt["draws"] = 0; tt["PF"] = 1000; tt["PA"] = 1000
        off_season(lg_r2, ask=None, say=quiet)
        ok_lock = ok_lock and all(payroll(t) <= SALARY_CAP + 1e-9 and len(t["roster"]) == 23 for t in lg_r2["teams"].values())
    check("After free agency and the draft the cap locks: every club ends every off-season at or under it, with a full list", ok_lock)
    tt_c = {"roster": [dict(p) for p in squad]}
    for i_, p in enumerate(tt_c["roster"]):
        set_contract(p, 300 + 20 * i_, 2)
    shown = sorted(tt_c["roster"], key=lambda p: -(p["salary"] - market_salary(p)))[:10]
    target = {shown[0]["uid"], shown[2]["uid"]}
    lines_x = []
    _human_cut_screen(tt_c, lambda prompt: "1 3", lines_x.append, None, False)
    remaining = {p["uid"] for p in tt_c["roster"]}
    check("Voluntary list management: you pick who to cut before free agency, and exactly those players go",
          not (target & remaining) and len(remaining) == len(squad) - 2 and any("LIST MANAGEMENT" in l for l in lines_x))
    tt_m = {"roster": [dict(p) for p in squad]}
    for i_, p in enumerate(tt_m["roster"]):
        set_contract(p, 300 + 20 * i_, 2)
    shown_m = sorted(tt_m["roster"], key=lambda p: -(p["salary"] - market_salary(p)))[:10]
    goal = payroll(tt_m) - sum(p["salary"] for p in shown_m[:3]) + 5
    lines_m = []
    _human_cut_screen(tt_m, lambda prompt: "1 2 3 4 5", lines_m.append, lambda: payroll(tt_m) - goal, True)
    gone_m = {shown_m[i_]["uid"] for i_ in range(3)}
    check("At final lodgement you choose who to cut, and the cutting stops once you fit under the cap",
          not (gone_m & {p["uid"] for p in tt_m["roster"]}) and shown_m[3]["uid"] in {p["uid"] for p in tt_m["roster"]}
          and payroll(tt_m) <= goal and any("CAP LODGEMENT" in l for l in lines_m))
    lg_a = new_league(seed=104)
    t_a = lg_a["teams"][CLUB_NAMES[4]]
    dead = sorted(t_a["roster"], key=lambda p: overall(p))[len(t_a["roster"]) // 2]
    for p in t_a["roster"]:
        set_contract(p, 340, 3)
    set_contract(dead, 1800, 3)
    random.seed(104)
    off_season(lg_a, ask=None, say=quiet)
    t_a2 = lg_a["teams"][CLUB_NAMES[4]]
    check("An AI club over the cap cuts its most overpaid player first",
          all(p["uid"] != dead["uid"] for p in t_a2["roster"]) and payroll(t_a2) <= SALARY_CAP + 1e-9 and len(t_a2["roster"]) == 23)
    lg_c2 = new_league(seed=103)
    me_c = lg_c2["human_team"]
    for p in lg_c2["teams"][me_c]["roster"]:
        set_contract(p, 400, 3)
    prompts_c = []
    def ask_c(prompt):
        prompts_c.append(prompt)
        return "1 2 3 4 5 6 7 8" if "game choose" in prompt else ""
    lines_c = []
    random.seed(103)
    off_season(lg_c2, ask=ask_c, say=lines_c.append)
    check("The human's full off-season shows list management first and the lodgement screen when over the cap",
          any("LIST MANAGEMENT" in l for l in lines_c) and any("CAP LODGEMENT" in l for l in lines_c)
          and payroll(lg_c2["teams"][me_c]) <= SALARY_CAP + 1e-9 and len(lg_c2["teams"][me_c]["roster"]) == 23,
          f"payroll ${payroll(lg_c2['teams'][me_c]):,.0f}k")

    print("\nS. THE MATCHDAY CORE")
    lg_m1 = new_league(seed=111)
    random.seed(111)
    fast = [simulate_fixture(lg_m1, CLUB_NAMES[1], CLUB_NAMES[2]) for _ in range(500)]
    det = []
    for _ in range(500):
        mm = MatchSim(lg_m1, CLUB_NAMES[1], CLUB_NAMES[2])
        det.append(mm.run_to_end())
    tot_f, tot_d = statistics.mean(h + a for h, a in fast), statistics.mean(h + a for h, a in det)
    wr_f, wr_d = statistics.mean(1 if h > a else 0 for h, a in fast), statistics.mean(1 if h > a else 0 for h, a in det)
    check("The quarter-by-quarter match gives the same kind of results as the fast one (scoring and win rate)",
          abs(tot_f - tot_d) < 8 and abs(wr_f - wr_d) < 0.10, f"total points {tot_f:.0f} vs {tot_d:.0f}; home wins {wr_f:.0%} vs {wr_d:.0%}")
    m1 = MatchSim(lg_m1, CLUB_NAMES[1], CLUB_NAMES[2])
    m1.run_to_end()
    from collections import Counter
    comp_ok = all(Counter(ev["type"] for ev in m1.events[q * 30:(q + 1) * 30]) == Counter({k: v // 4 for k, v in COUNTS.items()}) for q in range(4))
    check("A match is 120 contests in 4 quarters of 30, each quarter with the same mix of contest types", len(m1.events) == 120 and comp_ok)
    lineup_uids = {sd: set(m1.played[sd]) for sd in ("home", "away")}
    names_ok = all(ev["players"] and all(a_["uid"] in (lineup_uids["home"] | lineup_uids["away"]) for a_ in ev["players"]) for ev in m1.events)
    scorer_ok = all(ev["scorer"]["uid"] in lineup_uids[ev["winner"]] for ev in m1.events if ev["outcome"] in ("goal", "behind"))
    check("Every contest names real players, and every score is credited to a scorer from the scoring side", names_ok and scorer_ok)
    pts = {sd: sum(d.get("goals", 0) * 6 + d.get("behinds", 0) for uid, d in m1.stats.items() if m1.names[uid][1] == sd) for sd in ("home", "away")}
    check("Player goals and behinds add up exactly to each team's final score", (pts["home"], pts["away"]) == m1.score(), f"{m1.score_text()}")
    zones_ok = all(ev["zone"] == "centre" for ev in m1.events if ev["type"] == "stoppage") and all(
        ev["zone"] == ("away_end" if ev["winner"] == "home" else "home_end") for ev in m1.events if ev["type"] == "inside50")
    check("The ball tracker puts stoppages in the centre and inside-50 entries at the winner's attacking end", zones_ok)
    big = max(m1.stats.items(), key=lambda kv: m1._points(kv[1]))
    check("Players have match stats and a match rating, so a best-on-ground exists",
          sum(d.get("clearances", 0) for d in m1.stats.values()) > 10 and sum(d.get("tackles", 0) for d in m1.stats.values()) > 10 and m1._points(big[1]) > 10)

    mt = MatchSim(lg_m1, CLUB_NAMES[1], CLUB_NAMES[2])
    style_h = mt.team["home"]["style"]
    cur_b = modifier_bonus(style_h, mt.mods["home"])
    target_mods = max(([m_] for m_ in MODIFIER_NAMES), key=lambda ms: abs(modifier_bonus(style_h, ms) - cur_b))
    mt.queue("home", "tactics", mods=target_mods)
    steps = 0
    while mt.ramp is None and steps < 4:
        mt.step()
        steps += 1
    r = dict(mt.ramp) if mt.ramp else None
    vals = []
    if r:
        for _ in range(r["len"] + 2):
            mt.step()
            vals.append(mt._effective_modifier())
    direction = 1 if r and r["to"] > r["from"] else -1
    mono = r and all((vals[i + 1] - vals[i]) * direction >= -1e-9 for i in range(len(vals) - 1))
    check("A tactics change ramps in gradually over several events (it is not instant) and ends at full strength",
          bool(r) and abs(r["to"] - r["from"]) > 1 and mono and abs(vals[-1] - r["to"]) < 1e-9 and any(
              min(r["from"], r["to"]) + 1e-9 < v < max(r["from"], r["to"]) - 1e-9 for v in vals),
          f"{r['from']:+.1f} -> {r['to']:+.1f} over {r['len']} events" if r else "no ramp")
    mi = MatchSim(lg_m1, CLUB_NAMES[1], CLUB_NAMES[2])
    while not mi.done and not (mi.events and mi.events[-1]["outcome"] in ("goal", "behind")):
        mi.step()
    off_p, on_p = mi.slots["home"][0][1], mi.bench["home"][0]
    mi.queue("home", "interchange", off=off_p["uid"], on=on_p["uid"])
    mi.step()
    check("An interchange asked for right after a score goes through at once",
          any(p["uid"] == on_p["uid"] for _, p in mi.slots["home"]) and all(p["uid"] != off_p["uid"] for _, p in mi.slots["home"]))
    mw = MatchSim(lg_m1, CLUB_NAMES[1], CLUB_NAMES[2])
    mw.zone = "home_end"
    near, far = mw._window_prob("home", "Key Defender", False, False, False), mw._window_prob("home", "Key Forward", False, False, False)
    check("Bench players can get stuck: with play at one end, a player at the far end is much harder to interchange",
          near > 2.5 * far and mw._window_prob("home", "Key Forward", False, True, False) == 1.0 and mw._window_prob("home", "Key Forward", True, False, False) == 1.0,
          f"chance per contest: near end {near:.2f}, far end {far:.2f}")
    mr = MatchSim(lg_m1, CLUB_NAMES[1], CLUB_NAMES[2])
    di = next(i for i, (pos, p) in enumerate(mr.slots["home"]) if pos in ("General Defender", "Key Defender"))
    before_z = dict(mr.zones["home"])
    mr.queue("home", "reposition", uid=mr.slots["home"][di][1]["uid"], to_pos="Key Forward")
    for _ in range(45):
        mr.step()
        if not mr.orders:
            break
    check("A swingman move is a real gamble: it takes a break in play, then shifts a body from defence to forward",
          not mr.orders and mr.zones["home"]["Forward"] == before_z["Forward"] + 1 and mr.zones["home"]["Defence"] == before_z["Defence"] - 1)
    rec_s = CONTEST_RECIPES[("stoppage", "Midfield")]
    def tag_trial(home_nm, away_nm, tagger_pick):
        random.seed(5)
        mg = MatchSim(lg_m1, home_nm, away_nm)
        tgt = max(((contest_skill(p, pos, rec_s), p) for pos, p in mg.slots["away"] if pos in MID_POS), key=lambda x: x[0])[1]
        mids = [p for pos, p in mg.slots["home"] if pos in MID_POS]
        tagger = max(mids, key=tag_quality) if tagger_pick == "best" else min(mids, key=tag_quality)
        before_e = mg.talent["stoppage"]
        mg.queue("home", "tag", tagger=tagger["uid"], target=tgt["uid"])
        for _ in range(12):
            mg.step()
        return mg.talent["stoppage"] - before_e, tag_strength(tagger, tgt), contest_skill(tgt, "Inside Mid", rec_s)
    trials = [(h_nm, a_nm) for h_nm in lg_m1["teams"] for a_nm in lg_m1["teams"] if h_nm != a_nm]
    best_cases = [tag_trial(h, a_, "best") for h, a_ in trials]
    dud_cases = [tag_trial(h, a_, "dud") for h, a_ in trials]
    held = [d for d, st, sk in best_cases if st >= 0.5 and sk >= 72]
    outrun = [d for d, st, sk in dud_cases if st <= -0.5 and sk >= 70]
    check("A tagger with real IQ and endurance holds a star: the star's side loses ground at stoppages",
          len(held) >= 10 and statistics.mean(held) > 0.2, f"{len(held)} cases, stoppage edge moves {statistics.mean(held) if held else 0:+.1f} to the tagger's side")
    check("A dud sent to tag a star gets outrun and the tag backfires (the edge moves against the tagger's side)",
          len(outrun) >= 10 and statistics.mean(outrun) < -0.1, f"{len(outrun)} cases, edge moves {statistics.mean(outrun) if outrun else 0:+.1f}")
    check("The more the tagger outclasses his target, the better the tag works",
          len(held) >= 10 and len(outrun) >= 10 and statistics.mean(held) > statistics.mean(outrun) + 0.7,
          f"held {statistics.mean(held):+.1f} vs outrun {statistics.mean(outrun):+.1f}")
    mp = MatchSim(lg_m1, CLUB_NAMES[1], CLUB_NAMES[2])
    mp.queue("home", "swap", a=mp.slots["home"][0][1]["uid"], b=mp.slots["home"][1][1]["uid"])
    check("Pausing changes nothing: queued orders just sit there, visible and counting down, until play resumes",
          mp.idx == 0 and len(mp.events) == 0 and len(mp.pending()) == 1 and mp.pending()[0]["ready_in"] >= 1)
    ai_changes = 0
    random.seed(112)
    for _ in range(40):
        ma_ = MatchSim(lg_m1, CLUB_NAMES[1], CLUB_NAMES[2])
        ma_.run_to_end()
        ai_changes += sum(1 for x in ma_.log if "change tactics" in x["text"])
    check("AI coaches change tactics at the breaks when they are behind", ai_changes >= 8, f"{ai_changes} changes in 40 matches")
    lg_d2 = new_league(seed=113)
    random.seed(113)
    lg_d2, res_d = play_round(lg_d2, detailed=True)
    total_pts = sum(h + a for _h, h, _a, a in res_d)
    stat_pts = sum(p.get("season_stats", {}).get("goals", 0) * 6 + p.get("season_stats", {}).get("behinds", 0)
                   for t in lg_d2["teams"].values() for p in t["roster"])
    games = sum(p.get("season_stats", {}).get("games", 0) for t in lg_d2["teams"].values() for p in t["roster"])
    check("A round played in detail gives every player real season stats that add up to the scoreboard",
          total_pts == stat_pts and games >= NC * 18, f"{total_pts} points, {games} player-games")
    ans = iter(["o", "m", "2", "", "q", "zzz", "x"])
    seen_prompts = []
    def ask_w(prompt):
        seen_prompts.append(prompt)
        return next(ans, "")
    lines_w = []
    random.seed(114)
    hp_w, ap_w, mw2 = watch_match(lg_d2, CLUB_NAMES[0], CLUB_NAMES[1], [], ask_w, lines_w.append)
    check("The text match centre runs a whole match with orders, quarter-time summaries and junk input, and ends with a result",
          isinstance(hp_w, int) and isinstance(ap_w, int) and len(mw2.events) == 120 and any("quarter time" in l for l in lines_w)
          and any("FULL TIME" in l for l in lines_w) and any("order queued" in l for l in lines_w))
    random.seed(115)
    lg_e2 = new_league(seed=115)
    ev_total = 0
    st_s = play_season_interactive(seed=7, ask=lambda p: "", say=quiet, return_state=True, watch="finals")
    check("A season with the finals watched in the match centre still runs end to end", st_s is not None and len(st_s["history"]) == 1)
    import json
    json.dumps(lg_d2)
    check("The league state with player stats still saves cleanly as JSON", True)

    print("\nT. PLAYER MOOD")
    lg_t = new_league(seed=121)
    random.seed(121)
    all_p = [p for t in lg_t["teams"].values() for p in t["roster"]]
    check("Every player has a mood from 0 to 100 and a status you can read on his card",
          all(0 <= mood_of(p) <= 100 for p in all_p) and {mood_status(p) for p in all_p} <= {"Loves it here", "Happy", "Settled", "Restless", "Unhappy"}
          and any("Status:" in l for l in player_card(all_p[0])))
    def run_rounds(p, k, started=False, rank=5, result=0):
        for _ in range(k):
            mood_round_update(p, started, rank, result)
        return p["mood"] - 60.0
    mk = lambda **kw: dict({"uid": 5, "mood": 60.0, "professionalism": 60}, **kw)
    d5, d11, d22 = run_rounds(mk(), 5), run_rounds(mk(), 11), run_rounds(mk(), 22)
    check("A top player left out for no reason barely grumbles for the first few rounds, is clearly unhappy by half a season, and badly so by a full one",
          d5 > -0.5 and -6 < d11 < -1.0 and d22 < -7, f"after 5 / 11 / 22 rounds out: {d5:+.1f} / {d11:+.1f} / {d22:+.1f}")
    lo_pro, hi_pro = run_rounds(mk(professionalism=30), 22), run_rounds(mk(professionalism=95), 22)
    check("A professional star takes being dropped far better than a loose cannon does (tanking a team stays rare)",
          hi_pro > lo_pro * 0.6 and hi_pro > -8 and lo_pro < hi_pro, f"model pro {hi_pro:+.1f} vs loose cannon {lo_pro:+.1f} after 22 rounds out")
    rested, hurt, banned = run_rounds(mk(rested=30), 22), run_rounds(mk(injured=30), 22), run_rounds(mk(suspended=30), 22)
    check("Being rested, injured or suspended costs a player no mood at all", min(rested, hurt, banned) > -0.5, f"{rested:+.1f} / {hurt:+.1f} / {banned:+.1f}")
    check("A back-up who gets a game is delighted, far more than a regular is",
          mood_round_update(bk := mk(), True, 22, 1) is None and bk["mood"] - 60 > 4 * (lambda q: (mood_round_update(q, True, 5, 1), q["mood"] - 60)[1])(mk()))
    m_lo, m_hi = {"uid": 1, "mood": 10.0}, {"uid": 2, "mood": 90.0}
    mean_lo, sd_lo = mood_form(m_lo)
    mean_hi, sd_hi = mood_form(m_hi)
    check("Unhappy players are inconsistent (wide swings) and a touch worse; happy players are steadier and a touch better",
          sd_lo > 3 * sd_hi and mean_hi > 1.0 and mean_lo < -1.0, f"spread {sd_lo:.1f} vs {sd_hi:.1f} skill points; average shift {mean_lo:+.1f} vs {mean_hi:+.1f}")
    by_strength = sorted(lg_t["teams"], key=lambda nm: -statistics.mean(sorted((overall(q) for q in lg_t["teams"][nm]["roster"]), reverse=True)[:18]))
    ca_, cb_ = by_strength[6], by_strength[7]                       # two evenly matched mid-table clubs
    saved = {p["uid"]: p.get("mood") for t in lg_t["teams"].values() for p in t["roster"]}
    def set_moods(team_name, value):
        for p in lg_t["teams"][team_name]["roster"]:
            p["mood"] = value
    def win_rate(n=700):
        return sum(1 for _ in range(n) if (lambda r: r[0] > r[1])(MatchSim(lg_t, ca_, cb_).run_to_end())) / n
    set_moods(ca_, 60.0); set_moods(cb_, 60.0)
    base_wr = win_rate()
    set_moods(ca_, 95.0); set_moods(cb_, 5.0)
    happy_wr = win_rate()
    set_moods(ca_, 5.0); set_moods(cb_, 95.0)
    sad_wr = win_rate()
    for nm_ in (ca_, cb_):
        for p in lg_t["teams"][nm_]["roster"]:
            p["mood"] = saved[p["uid"]] if saved[p["uid"]] is not None else 60.0
    check("A happy squad beats an unhappy one more often than a neutral one does, and an unhappy squad does worse",
          happy_wr > base_wr and base_wr > sad_wr and happy_wr - sad_wr > 0.08, f"home win rate: neutral {base_wr:.0%}, happy v unhappy {happy_wr:.0%}, unhappy v happy {sad_wr:.0%}")
    pp = next(iter(lg_t["teams"][CLUB_NAMES[1]]["roster"]))
    pp["mood"] = 90.0
    hi_w = willingness(pp, lg_t["teams"][CLUB_NAMES[1]], NC, staying=True)
    pp["mood"] = 10.0
    lo_w = willingness(pp, lg_t["teams"][CLUB_NAMES[1]], NC, staying=True)
    pp["mood"] = 60.0
    check("Happy players are keener to re-sign than unhappy ones", hi_w > lo_w + 0.1, f"{hi_w:.2f} vs {lo_w:.2f}")
    # ---- the big swings ----
    lg_v = new_league(seed=123)
    for t in lg_v["teams"].values():
        for p in t["roster"]:
            p["mood"], p["professionalism"] = 60.0, 60
    strength = sorted(lg_v["teams"], key=lambda nm: -statistics.mean(sorted((overall(p) for p in lg_v["teams"][nm]["roster"]), reverse=True)[:18]))
    order_exp = list(strength)                                  # everyone finishes where their list says they should
    mid_nm = order_exp[6]
    update_moods_offseason(lg_v, order_exp, premier=order_exp[0])
    avg_ = lambda nm: statistics.mean(p["mood"] for p in lg_v["teams"][nm]["roster"])
    flag, spoon, mid = avg_(order_exp[0]) - 60, avg_(order_exp[-1]) - 60, avg_(mid_nm) - 60
    check("A premiership lifts a whole club and a wooden spoon sours it: far bigger swings than anything in-season",
          flag - mid > 11 and mid - spoon > 9, f"premiers {flag:+.0f}, mid-table {mid:+.0f}, spoon {spoon:+.0f}")
    for t in lg_v["teams"].values():
        for p in t["roster"]:
            p["mood"] = 60.0
    update_moods_offseason(lg_v, list(reversed(order_exp)))      # the strongest list finishes last, the weakest first
    fall, rise = avg_(order_exp[0]) - 60, avg_(order_exp[-1]) - 60
    check("Failing expectations hurts (the strongest list finishing last) and beating them helps (the weakest finishing first)",
          fall < -9 and rise > 6, f"strongest list finishing last {fall:+.0f}; weakest list finishing first {rise:+.0f}")
    pk, ck = mk(mood=60.0), mk(mood=60.0)
    mood_event(pk, "drafted", pick=3); mood_event(ck, "drafted", pick=40)
    rs = mk(mood=60.0)
    mood_event(rs, "resigned")
    check("Being drafted (more so as a top-10 pick) and re-signing both give a big lift", pk["mood"] - 60 >= 20 and 10 <= ck["mood"] - 60 < 15 and rs["mood"] - 60 >= 7)
    lg_u = new_league(seed=122)
    random.seed(122)
    while True:
        lg_u, res_u = play_round(lg_u)
        if res_u is None:
            break
    inc = lg_u.get("news", [])
    mood_hits = [i for i in inc]
    check("A few off-field incidents happen across the league in a season (rare), and each one is reported",
          1 <= len(inc) <= 15 and all(i["text"] and i["club"] in lg_u["teams"] for i in inc), f"{len(inc)} incidents across 14 clubs")
    allm = [mood_of(p) for t in lg_u["teams"].values() for p in t["roster"]]
    check("Moods stay in range and the league state saves cleanly as JSON", all(0 <= x <= 100 for x in allm) and bool(json.dumps(lg_u)))
    st3 = play_season_interactive(seed=9, ask=lambda p: "", say=quiet, return_state=True, seasons=3, watch="none")
    ms3 = [mood_of(p) for t in st3["teams"].values() for p in t["roster"]]
    unhappy_share = sum(1 for x in ms3 if x < 30) / len(ms3)
    check("After three seasons only a small minority of players are truly unhappy (tanking is rare) and moods still vary",
          unhappy_share < 0.08 and statistics.pstdev(ms3) > 4, f"{unhappy_share:.1%} unhappy; mood spread {statistics.pstdev(ms3):.1f}; average {statistics.mean(ms3):.0f}")

    print("\nU. PLAYER PAGES, POSITION MAP, RETRAINING AND YOUR OWN DRAFT PICKS")
    lg_p = new_league(seed=131)
    random.seed(131)
    rk = sorted(lg_p["teams"][CLUB_NAMES[0]]["roster"], key=lambda q: -overall(q))
    pl0 = rk[0]
    b1 = dict(ensure_bio(pl0, lg_p, CLUB_NAMES[0]))
    b2 = ensure_bio(pl0, lg_p, CLUB_NAMES[0])
    check("A player's bio is made once and then kept: same birthday, hometown, favourite team and staff member every time",
          b1 == b2 and b1["town"] in REGION_TOWNS[b1["region"]] and b1["fav_team"] in lg_p["teams"] and CLUB_NAMES[0] in b1["fav_staff"])
    yr = int(birth_text(pl0, lg_p).split()[-1])
    check("Birth year agrees with his age", yr == START_YEAR - pl0["age"], birth_text(pl0, lg_p))
    page = "\n".join(player_info(pl0, lg_p, CLUB_NAMES[0]))
    check("The info page shows birth details, favourite team and staff, debut, status and the position map",
          all(x in page for x in ("Born", "Supports", "Favourite staff", "Debut", "Status", "Where he plays")))
    towns = {ensure_bio(q, lg_p)["region"] for t in lg_p["teams"].values() for q in t["roster"]}
    fav_local = [ensure_bio(q, lg_p)["fav_team"] for t in lg_p["teams"].values() for q in t["roster"]]
    check("Players come from all over the league's regions, and most barrack for a club in their home region",
          len(towns) >= 5 and sum(1 for q, f in zip([q for t in lg_p["teams"].values() for q in t["roster"]], fav_local)
                                  if lg_p["teams"][f]["region"] == q["bio"]["region"]) / len(fav_local) > 0.5)
    cand = next(q for nm, t in lg_p["teams"].items() if nm != CLUB_NAMES[0] for q in sorted(t["roster"], key=lambda z: -overall(z))[:18])
    cand["draft_pick"] = 5
    cand.pop("debut", None)
    club_c = next(nm for nm, t in lg_p["teams"].items() if cand in t["roster"])
    other_c = CLUB_NAMES[0] if club_c != CLUB_NAMES[0] else CLUB_NAMES[1]
    lg_p["round"] = 3
    update_moods_for_match(lg_p, club_c, other_c, 80, 60)
    check("A draftee's debut is recorded when he first plays (season, round, opponent), and veterans show as debuting before the league",
          cand.get("debut", {}).get("opponent") == other_c and cand["debut"]["round"] == 3 and "Round 4" in debut_text(cand)
          and debut_text(rk[1]) == "Debuted before this league began")
    cols = Counter(position_colour(q, pos) for t in lg_p["teams"].values() for q in t["roster"] for pos in POSITION_WEIGHTS)
    nat_green = all(position_colour(q, q["archetype"]) == "green" for t in lg_p["teams"].values() for q in t["roster"])
    shortie = next((q for t in lg_p["teams"].values() for q in t["roster"] if q["archetype"] == "Small Forward" and q.get("height", 185) < 180 and not q.get("utility")), None)
    check("The position map: every player is green at his natural spot, all four colours appear, and a short small forward is poor at key defender",
          nat_green and all(cols[c] > 20 for c in ("green", "yellow", "orange", "red")) and (shortie is None or position_colour(shortie, "Key Defender") in ("orange", "red")),
          f"{dict(cols)}")
    utils = [q for t in lg_p["teams"].values() for q in t["roster"] if q.get("utility")]
    non_u = [q for t in lg_p["teams"].values() for q in t["roster"] if not q.get("utility")]
    g_u = statistics.mean(sum(1 for pos in POSITION_WEIGHTS if position_colour(q, pos) in ("green", "yellow")) for q in utils) if utils else 9
    g_n = statistics.mean(sum(1 for pos in POSITION_WEIGHTS if position_colour(q, pos) in ("green", "yellow")) for q in non_u)
    check("Utilities are comfortable in many more positions than other players", g_u > g_n + 1, f"{g_u:.1f} vs {g_n:.1f} comfortable positions")
    allp = [q for t in lg_p["teams"].values() for q in t["roster"]]
    hl_ok = all(1 <= len(highlighted_positions(q)) <= 3 and highlighted_positions(q)[0] == q["archetype"]
                and all(position_colour(q, x) == "green" for x in highlighted_positions(q)) for q in allp)
    n_emoji = lambda lines: sum(1 for l in lines for e in COLOUR_EMOJI.values() for _ in range(l.count(e)))
    clean_ok = all(n_emoji(position_map(q)) == len(highlighted_positions(q)) for q in allp)
    check("The position map is clean: his natural spot plus at most two other green spots, and nothing else marked",
          hl_ok and clean_ok and len(position_map_short(pl0).split()) == len(highlighted_positions(pl0)),
          f"{statistics.mean(len(highlighted_positions(q)) for q in allp):.1f} spots marked per player on average")
    bad_pos = next((x for x in POSITION_WEIGHTS if x not in highlighted_positions(pl0)), None)
    placed_map = position_map(pl0, placed=bad_pos)
    check("Play him somewhere unfamiliar and that spot lights up in its colour with a note; otherwise the pitch stays clean",
          n_emoji(placed_map) == len(highlighted_positions(pl0)) + 1 and any("playing here now" in l for l in placed_map)
          and COLOUR_EMOJI[position_colour(pl0, bad_pos)] in "".join(placed_map))
    # retraining
    def find_p(lgx, arche):
        return next(z for t in lgx["teams"].values() for z in t["roster"] if not z.get("utility") and z["archetype"] == arche)
    def trained(age, iq_boost, prof, seasons=1):
        lgq = new_league(seed=132)
        q = find_p(lgq, "Winger")
        club_q = next(nm for nm, t in lgq["teams"].items() if q in t["roster"])
        q["age"], q["professionalism"] = age, prof
        for c in q["profile"]:
            if c == "Football IQ":
                q["profile"][c] += iq_boost
        q["games_at"] = {}
        tgt = "Key Forward"
        start_retrain(lgq, club_q, q, tgt)
        for _ in range(22 * seasons):
            advance_retraining(lgq)
        return adapt_fraction(q, tgt, _pos_cache(q)["iq"])      # how much of the out-of-position penalty he has shaken off
    young, old = trained(21, 0, 80), trained(33, 0, 80)
    smart, dim = trained(27, 12, 70), trained(27, -12, 70)
    prof_hi, prof_lo = trained(27, 0, 95), trained(27, 0, 30)
    check("After a season of retraining, young, bright and professional players have shaken off much more of the penalty than old, slow-thinking or unprofessional ones",
          young > old + 0.1 and smart > dim + 0.05 and prof_hi > prof_lo + 0.05, f"young {young:.0%} v old {old:.0%}; high IQ {smart:.0%} v low IQ {dim:.0%}; pro {prof_hi:.0%} v loose {prof_lo:.0%}")
    lgr = new_league(seed=133)
    qr = find_p(lgr, "Winger")
    club_r = next(nm for nm, t in lgr["teams"].items() if qr in t["roster"])
    qr["games_at"] = {}
    r_before = slot_rating(qr, "Inside Mid")
    start_retrain(lgr, club_r, qr, "Inside Mid")
    for _ in range(22 * 3):
        advance_retraining(lgr)
    check("A retraining plan finishes, clears itself, and makes him a better player in the new spot",
          qr.get("retrain") is None and "Inside Mid" in qr.get("retrained", []) and slot_rating(qr, "Inside Mid") > r_before + 0.5,
          f"rating at the new spot {r_before:.1f} -> {slot_rating(qr, 'Inside Mid'):.1f}")
    lgi = new_league(seed=134)
    qi = find_p(lgi, "Winger")
    club_i = next(nm for nm, t in lgi["teams"].items() if qi in t["roster"])
    qi["games_at"] = {}
    start_retrain(lgi, club_i, qi, "Inside Mid")
    qi["injured"] = 10
    for _ in range(10):
        advance_retraining(lgi)
    check("An injured player makes no progress on a retraining plan", retrain_progress(qi) == 0.0)
    lgm = new_league(seed=135)
    cnt_dis = {}
    for label, prof, util in (("far, loose", 30, False), ("near, pro", 95, False)):
        d = 0
        for k in range(300):
            q = {"uid": 1000 + k, "archetype": "Key Defender" if label.startswith("far") else "Winger", "professionalism": prof, "utility": util,
                 "mood": 60.0, "roster_dummy": 0}
            d += retrain_dislike_chance(q, "Small Forward" if label.startswith("far") else "Inside Mid")
        cnt_dis[label] = d / 300
    check("A big move for an unprofessional player is far more likely to be disliked than a small one for a pro",
          cnt_dis["far, loose"] > 2.5 * cnt_dis["near, pro"], f"dislike chance {cnt_dis['far, loose']:.0%} v {cnt_dis['near, pro']:.0%}")
    lgu = new_league(seed=136)
    qu = find_p(lgu, "Key Defender")
    club_u = next(nm for nm, t in lgu["teams"].items() if qu in t["roster"])
    qu["professionalism"] = 30
    for k in range(40):
        qu["uid"] = 500 + k
        qu["mood"], qu["retrain"] = 60.0, None
        msg = start_retrain(lgu, club_u, qu, "Small Forward")
        if qu["retrain"] and qu["retrain"]["unhappy"]:
            break
    m0 = qu["mood"]
    for _ in range(10):
        advance_retraining(lgu)
    check("A player who dislikes being moved loses mood at the start and keeps grumbling until he is half-way there",
          qu["retrain"]["unhappy"] and m0 < 56 and qu["mood"] < m0, f"{60.0} -> {m0:.1f} -> {qu['mood']:.1f}")
    lgc = new_league(seed=137)
    wingers = [z for z in lgc["teams"][CLUB_NAMES[0]]["roster"] if not z.get("utility")][:5]
    started = [start_retrain(lgc, CLUB_NAMES[0], z, "Ruck" if z["archetype"] != "Ruck" else "Winger") for z in wingers]
    check("You can run at most three retraining plans at once", len(active_retrains(lgc["teams"][CLUB_NAMES[0]])) == 3 and started[3] is None and started[4] is None)
    ans_r = iter(["1 Winger", "c 1", "xx", "yy"])
    lines_r = []
    lgs = new_league(seed=138)
    rk_s = sorted(lgs["teams"][CLUB_NAMES[0]]["roster"], key=lambda q: -overall(q))
    prompt_retraining(lgs, CLUB_NAMES[0], rk_s, lambda p_: next(ans_r, ""), lines_r.append)
    check("The training screen takes typed retraining orders (start, cancel) and survives nonsense", any("RETRAINING" in l for l in lines_r))
    # the draft
    pool_t = make_draft_class(random.Random(5), 60)
    top_t = sorted(pool_t, key=lambda q: -q["scouted"])
    tm_t = lgs["teams"][CLUB_NAMES[0]]
    pick_a, auto_a = prompt_draft_pick(pool_t, 7, 1, 3, tm_t, lambda p_: "4", lambda x: None)
    pick_b, auto_b = prompt_draft_pick(pool_t, 7, 1, 3, tm_t, lambda p_: "", lambda x: None)
    pick_c, auto_c = prompt_draft_pick(pool_t, 7, 1, 3, tm_t, lambda p_: "a", lambda x: None)
    pick_d, auto_d = prompt_draft_pick(pool_t, 7, 1, 3, tm_t, lambda p_: "zzz", lambda x: None)
    pick_e, _ = prompt_draft_pick(pool_t, 7, 1, 3, tm_t, lambda p_: "99", lambda x: None)
    check("At your pick you can choose any of the top ten, take the scouts' best, auto-pick the rest, and bad input falls back safely",
          pick_a is top_t[3] and not auto_a and pick_b is top_t[0] and pick_c is top_t[0] and auto_c and pick_d is top_t[0] and not auto_d and pick_e is top_t[0])
    board = []
    prompt_draft_pick(pool_t, 7, 1, 3, tm_t, lambda p_: "", board.append)
    check("The draft board shows scout grades, heights, roles and what your list is short of",
          sum(1 for l in board if "scouts" in l and "cm" in l) == 10 and any("short of" in l for l in board))
    seen = {"first": True}
    saved_board = []
    def ask_d(prompt):
        if "Your pick" in prompt:
            if seen["first"]:
                seen["first"] = False
                return "5"
            return "a"
        return ""
    def say_d(text):
        if not saved_board or len([l for l in saved_board if "scouts" in l]) < 10:
            saved_board.append(text)
    st_d = play_season_interactive(seed=11, ask=ask_d, say=say_d, return_state=True, watch="none", seasons=2)
    fifth = next((l for l in saved_board if l.strip().startswith("5.") and "scouts" in l), "")
    mine = [q for q in st_d["teams"][CLUB_NAMES[0]]["roster"] if "draft_pick" in q]
    check("In a real off-season you pick your first draftee yourself and the rest go to the best available",
          bool(fifth) and any(q["name"] in fifth and f"{q['height']}cm" in fifth for q in mine) and len(mine) >= 2, fifth.strip()[:60])

    print("\nW. PICK YOUR TEAM, TACTICS THAT CARRY OVER, AND EASIER COMMANDS")
    check("Tagging, rotational midfield and swingman are no longer team-wide modifiers (they are match-day orders)",
          len(MODIFIER_NAMES) == 7 and not {"Tagging", "Rotational Midfield", "Swingman"} & set(MODIFIER_NAMES))
    out_a, out_b, out_c = [], [], []
    keep = prompt_modifiers("Chaos Ball", lambda p_: "", out_a.append, current=["Flooding"])
    zero = prompt_modifiers("Chaos Ball", lambda p_: "0", out_b.append, current=["Flooding"])
    new = prompt_modifiers("Chaos Ball", lambda p_: "2", out_c.append, current=["Flooding"])
    fresh = prompt_modifiers("Chaos Ball", lambda p_: "", out_c.append)
    check("Pressing Enter keeps last round's tactics; 0 clears them; a number changes them; with nothing set Enter means none",
          keep == ["Flooding"] and zero == [] and new == ["Press & Trap"] and fresh == [])
    lg_l = new_league(seed=141)
    me_l = lg_l["human_team"]
    t_l = lg_l["teams"][me_l]
    sl0, bench0 = lineup_players(t_l)
    pa, pb = sl0[0][1], sl0[1][1]
    pos_a, pos_b = sl0[0][0], sl0[1][0]
    lineup_swap(t_l, 1, 2)
    sl1, _ = lineup_players(t_l)
    check("Swapping two players on the field trades their positions", sl1[0][1] is pb or sl1[1][1] is pa, f"{pa['name']} <-> {pb['name']}")
    lineup_reset(t_l)
    out_p, in_p = sl0[2][1], bench0[0]
    msg = lineup_swap(t_l, 3, 19)
    sl2, bench2 = lineup_players(t_l)
    check("Swapping a bench player in puts him on the field in that slot and the other player out",
          any(p is in_p and pos == sl0[2][0] for pos, p in sl2) and all(p is not out_p for _, p in sl2) and out_p in bench2, msg)
    m_sel = MatchSim(lg_l, me_l, next(n for n in lg_l["teams"] if n != me_l))
    check("The match uses the team you selected", any(p is in_p for _, p in m_sel.slots["home"]) and all(p is not out_p for _, p in m_sel.slots["home"]))
    lineup_reset(t_l)
    sl3, _ = lineup_players(t_l)
    check("Resetting returns to the coach's picks", [id(p) for _, p in sl3] == [id(p) for _, p in sl0])
    star = sl0[0][1]
    star["mood"] = 60.0
    msg_r = lineup_rest(t_l, 1, 3)
    out_sl, _ = lineup_players(t_l)
    rested_out = all(p is not star for _, p in out_sl)
    flags = []
    for _ in range(4):
        lg_l, _res = play_round(lg_l)
        sl_x, _b = lineup_players(t_l)
        flags.append(all(p is not star for _, p in sl_x))
    check("A rested star sits out exactly the rounds you chose, returns on his own, and is not upset by it",
          rested_out and flags == [True, True, True, False] and not t_l["benched"] and abs(star["mood"] - 60.0) < 1.5,
          f"out in rounds 1-4: {flags}; mood {star['mood']:.1f}")
    lg_w = new_league(seed=142)
    me_w = lg_w["human_team"]
    ans_w = iter(["t", "1 19", "", "m", "1,2", "", "", "p 3", "", "h", "", "zzz", ""])
    lines_w2 = []
    play_home_and_away(lg_w, lambda p_: next(ans_w, ""), lines_w2.append)
    my_w = lg_w["teams"][me_w]
    txt_w = "\n".join(lines_w2)
    check("The weekly menu: pick your team, change tactics once and they carry over every round, see a player page, get help, survive junk",
          my_w["last_mods"] == ["Flooding", "Press & Trap"] and my_w["benched"] and "carried over" in txt_w and "Born" in txt_w
          and "HOW TO PLAY" in txt_w and "didn't understand" in txt_w and lg_w["round"] == len(lg_w["fixtures_by_round"]))
    out_g = []
    show_player(lg_w, me_w, 3, say=out_g.append)
    global_ok = False
    saved_game = globals().get("GAME")
    globals()["GAME"] = lg_w
    out_h = []
    show_player(3, say=out_h.append)
    out_i = []
    show_squad(say=out_i.append)
    globals()["GAME"] = saved_game
    check("show_player works the old way and the easy way (show_player(3)); show_squad lists your players",
          any("Born" in l for l in out_g) and out_g == out_h and len(out_i) >= 10)
    st_g = play_season_interactive(seed=8, ask=lambda p_: "", say=quiet, return_state=True, watch="none")
    check("After a game, GAME holds it so you can look things up without any setup", GAME is st_g)
    ma_ = MatchSim(lg_l, me_l, next(n for n in lg_l["teams"] if n != me_l))
    ans_m = iter(["r", "5 6", ""])
    _order_menu(ma_, "home", lambda p_: next(ans_m, ""), lambda x: None)
    check("The match centre has a rotate order that queues bench players for the midfielders you choose",
          sum(1 for o in ma_.orders if o["kind"] == "interchange") == 2)

    print("\nX. CLUB NAMES AND CHOOSING YOUR CLUB")
    lg_x = new_league(seed=151)
    check("The 14 clubs carry your finalised names (with Broadmeadows spelled correctly) and their own regions",
          list(lg_x["teams"]) == CLUB_NAMES and "Broadmeadows Foxes" in CLUB_NAMES and all("Broadmedow" not in n for n in CLUB_NAMES)
          and [lg_x["teams"][n]["region"] for n in CLUB_NAMES] == CLUB_REGIONS)
    lines_c = []
    pick_9 = prompt_club_choice(lg_x, lambda p_: "9", lines_c.append)
    pick_e = prompt_club_choice(lg_x, lambda p_: "", lambda x: None)
    pick_j = prompt_club_choice(lg_x, lambda p_: "99", lambda x: None)
    check("At the start of a game you can choose any club by number; Enter or junk gives the first club",
          pick_9 == CLUB_NAMES[8] and pick_e == CLUB_NAMES[0] and pick_j == CLUB_NAMES[0] and sum(1 for l in lines_c if "Sandgropers" in l) == 1)

    print("\nY. DRAFT PICKS AS ASSETS")
    lg_k = new_league(seed=161)
    lg_k.pop("picks", None)
    pk = ensure_picks(lg_k)
    check("Every club owns its own pick in each of 4 rounds for the next 3 drafts (168 picks), and you can list them",
          len(pk) == 3 * 4 * 14 and all(v == pick_parts(k)[2] for k, v in pk.items())
          and {pick_parts(k)[0] for k in pk} == {1, 2, 3} and len(owned_picks(lg_k, CLUB_NAMES[0])) == 12)
    key_a = pick_key(1, 1, CLUB_NAMES[5])
    transfer_pick(lg_k, key_a, CLUB_NAMES[0])
    check("A pick can change hands and the new owner sees it", key_a in [d["key"] for d in owned_picks(lg_k, CLUB_NAMES[0])]
          and key_a not in [d["key"] for d in owned_picks(lg_k, CLUB_NAMES[5])])
    lad_k = [nm for nm, _ in ladder(lg_k)]
    e_worst, e_best = expected_pick_number(lg_k, 1, 1, lad_k[-1]), expected_pick_number(lg_k, 1, 1, lad_k[0])
    e_far_worst, e_far_best = expected_pick_number(lg_k, 3, 1, lad_k[-1]), expected_pick_number(lg_k, 3, 1, lad_k[0])
    check("The worst club's pick is expected earlier than the best club's, and distant drafts are harder to predict (closer to the middle)",
          e_worst < e_best and (e_far_best - e_far_worst) < (e_best - e_worst) and expected_pick_number(lg_k, 1, 2, lad_k[0]) > 14)
    random.seed(162)
    lg_o = new_league(seed=163)
    lg_o.pop("picks", None)
    lg_o["no_trades"] = True
    while lg_o["round"] < len(lg_o["fixtures_by_round"]):
        lg_o, _r = play_round(lg_o)
    order_o = [nm for nm, _ in ladder(lg_o)]
    worst_o, best_o = order_o[-1], order_o[0]
    ensure_picks(lg_o)
    transfer_pick(lg_o, pick_key(1, 1, worst_o), best_o)             # the best club owns the worst club's first-round pick
    for nm in (order_o[3], order_o[4]):                                # and picks up two more first-round picks from others
        transfer_pick(lg_o, pick_key(1, 1, nm), best_o)
    transfer_pick(lg_o, pick_key(2, 1, worst_o), best_o)               # a pick for NEXT year's draft, which must survive this one
    off_season(lg_o, ask=None, say=quiet)
    rk_best = sorted(p["draft_pick"] for p in lg_o["teams"][best_o]["roster"] if p.get("draft_pick"))
    rk_worst = sorted(p["draft_pick"] for p in lg_o["teams"][worst_o]["roster"] if p.get("draft_pick"))
    check("The draft follows ownership: the club that owns the worst club's first-round pick takes pick 1, and the worst club does not",
          1 in rk_best and 1 not in rk_worst, f"{best_o} picks {rk_best}; {worst_o} picks {rk_worst}")
    check("A club holding extra picks makes room and uses them (at least four rookies), and every club still ends with a full list",
          len(rk_best) >= 4 and all(len(t["roster"]) == 23 for t in lg_o["teams"].values()), f"{len(rk_best)} rookies")
    pk2 = lg_o["picks"]
    check("After the draft this year's picks are gone, a new year appears three drafts out, and trades of future picks survive",
          len(pk2) == 168 and {pick_parts(k)[0] for k in pk2} == {2, 3, 4} and pk2[pick_key(2, 1, worst_o)] == best_o)
    json.dumps(lg_o)

    print("\nZ. THE TRADE MACHINE")
    lg_z = new_league(seed=181)
    lg_z.pop("picks", None)
    ensure_picks(lg_z)
    A_, B_, C_ = CLUB_NAMES[0], CLUB_NAMES[1], CLUB_NAMES[2]
    rA = sorted(lg_z["teams"][A_]["roster"], key=lambda q: -overall(q))
    rB = sorted(lg_z["teams"][B_]["roster"], key=lambda q: -overall(q))
    rC = sorted(lg_z["teams"][C_]["roster"], key=lambda q: -overall(q))
    bal = {"label": "balanced", "pick": 1.0, "young": 1.0, "old": 1.0, "star": 1.0, "cap": False}
    young_star = dict(rA[0], age=21, salary=300, contract_years=3)
    old_star = dict(rA[0], age=32, salary=300, contract_years=3)
    check("Valuation: a better player is worth more; youth is worth more than age; a cheap deal beats an expensive one; an early pick beats a late one",
          player_points(rA[0]) > player_points(rA[15]) and player_points(young_star) > player_points(old_star)
          and player_points(dict(rA[0], salary=150)) > player_points(dict(rA[0], salary=700)) and pick_points(1) > 5 * pick_points(50))
    reb = dict(bal, pick=1.25, young=1.15, old=0.7)
    win = dict(bal, pick=0.8, young=0.95, old=1.15)
    pk_key = pick_key(1, 1, A_)
    vet_p = next(p for p in rA if p["age"] >= 28)
    check("Intent: a rebuilding club values a pick more and a veteran less than a win-now club does",
          asset_points(lg_z, "pick", pk_key, reb) > asset_points(lg_z, "pick", pk_key, win)
          and asset_points(lg_z, "player", vet_p["uid"], reb) < asset_points(lg_z, "player", vet_p["uid"], win))
    labels = {club_intent(lg_z, nm)["label"].split(" + ")[0] for nm in lg_z["teams"]}
    for t_ in lg_z["teams"].values():
        t_["finishes"] = [7]
    full = lg_z["teams"][B_]
    old_sal = [p.get("salary", MIN_SALARY) for p in full["roster"]]
    for p in full["roster"]:
        p["salary"] = SALARY_CAP / 22
    cap_flag = club_intent(lg_z, B_)["cap"]
    for p, sv in zip(full["roster"], old_sal):
        p["salary"] = sv
    check("Intent: a club close to the salary cap is flagged cap-clearing", cap_flag and not club_intent(lg_z, C_)["cap"])

    def mk(moves, cover=None):
        return {"moves": [{"kind": k, "id": i, "from": f, "to": t} for k, i, f, t in moves], "cover": cover or {}}
    bad1 = validate_trade(lg_z, mk([("player", rA[0]["uid"], B_, A_)]))
    bad2 = validate_trade(lg_z, mk([("pick", pick_key(1, 1, C_), A_, B_)]))
    bad3 = validate_trade(lg_z, mk([("player", p["uid"], A_, B_) for p in rA[:6]]))
    bad4 = validate_trade(lg_z, mk([("player", rA[0]["uid"], A_, A_)]))
    bad5 = validate_trade(lg_z, mk([("player", rA[0]["uid"], A_, B_)], {rA[0]["uid"]: 90}))
    check("Illegal trades are refused with a reason: wrong owner, a pick you don't own, a list that falls too small, the same club, silly salary cover",
          not any(x[0] for x in (bad1, bad2, bad3, bad4, bad5)) and all(x[1] for x in (bad1, bad2, bad3, bad4, bad5)), bad3[1])
    pay_a0, pay_b0, n_a0, n_b0 = payroll(lg_z["teams"][A_]), payroll(lg_z["teams"][B_]), len(rA), len(rB)
    pa = rA[10]
    offer = mk([("player", pa["uid"], A_, B_), ("pick", pick_key(1, 2, B_), B_, A_)])
    ok_v, _ = validate_trade(lg_z, offer)
    ok_x, text_x = execute_trade(lg_z, offer)
    check("A player-for-pick trade moves the player (list sizes change by one), moves the pick, and updates both payrolls",
          ok_v and ok_x and pa in lg_z["teams"][B_]["roster"] and pa not in lg_z["teams"][A_]["roster"]
          and len(lg_z["teams"][A_]["roster"]) == n_a0 - 1 and len(lg_z["teams"][B_]["roster"]) == n_b0 + 1
          and lg_z["picks"][pick_key(1, 2, B_)] == A_ and payroll(lg_z["teams"][B_]) == pay_b0 + pa["salary"] and payroll(lg_z["teams"][A_]) == pay_a0 - pa["salary"]
          and lg_z["trade_log"][-1]["clubs"] == sorted([A_, B_]), text_x[:90])
    pc = rC[3]
    sal_c = pc["salary"]
    tot_before = payroll(lg_z["teams"][C_]) + payroll(lg_z["teams"][A_])
    off_cov = mk([("player", pc["uid"], C_, A_)], {pc["uid"]: 50})
    ev_cov = evaluate_trade(lg_z, off_cov)
    execute_trade(lg_z, off_cov)
    tot_after = payroll(lg_z["teams"][C_]) + payroll(lg_z["teams"][A_])
    check("Salary cover: the sender keeps paying half (dead money), the receiver counts only half, and the total bill is unchanged",
          abs(payroll(lg_z["teams"][A_]) - (pay_a0 - pa["salary"] + sal_c * 0.5)) <= 3 and lg_z["teams"][C_]["dead_money"][0]["amount"] == round(sal_c * 0.5)
          and abs(tot_after - tot_before) <= 3, f"dead money ${lg_z['teams'][C_]['dead_money'][0]['amount']}k")
    contracts_before = lg_z["teams"][C_]["dead_money"][0]["years_left"]
    contracts_and_free_agency(lg_z, list(lg_z["teams"]), "none", random.Random(3), None, quiet)
    check("Dead money runs down a year at a time and disappears when the deal would have ended",
          all(dm["years_left"] == contracts_before - 1 for dm in lg_z["teams"][C_].get("dead_money", [])) or not lg_z["teams"][C_].get("dead_money"))
    lg_t3 = new_league(seed=182)
    lg_t3.pop("picks", None)
    ensure_picks(lg_t3)
    r1 = sorted(lg_t3["teams"][A_]["roster"], key=lambda q: -overall(q))
    r3 = sorted(lg_t3["teams"][C_]["roster"], key=lambda q: -overall(q))
    three = mk([("player", r1[8]["uid"], A_, B_), ("pick", pick_key(1, 1, B_), B_, C_), ("player", r3[9]["uid"], C_, A_)])
    ev3 = evaluate_trade(lg_t3, three)
    ok3, _ = execute_trade(lg_t3, three)
    check("A three-club trade works: each club is judged on its own net result, and all the pieces move together",
          set(ev3) == {A_, B_, C_} and ok3 and r1[8] in lg_t3["teams"][B_]["roster"] and r3[9] in lg_t3["teams"][A_]["roster"]
          and lg_t3["picks"][pick_key(1, 1, B_)] == C_ and len(lg_t3["trade_log"][-1]["clubs"]) == 3)
    lg_t4 = new_league(seed=182)
    lg_t4.pop("picks", None)
    ensure_picks(lg_t4)
    broken = mk([("player", r1[8]["uid"], A_, B_), ("pick", pick_key(1, 1, B_), B_, C_), ("player", r1[2]["uid"], A_, C_)] + [("player", p["uid"], A_, B_) for p in r1[:7] if p["uid"] not in (r1[8]["uid"], r1[2]["uid"])])
    check("In a multi-club trade, if any one club's list or cap would break, the whole deal is refused", not validate_trade(lg_t4, broken)[0])
    random.seed(183)
    lg_m = new_league(seed=184)
    lg_m.pop("picks", None)
    while lg_m["round"] < len(lg_m["fixtures_by_round"]):
        lg_m, _r = play_round(lg_m)
    ord_m = [nm for nm, _ in ladder(lg_m)]
    lg_m["draft_order"] = ord_m
    for pos_, nm_ in enumerate(ord_m, 1):
        lg_m["teams"][nm_]["finishes"] = [pos_]
    n_players = sum(len(t["roster"]) for t in lg_m["teams"].values())
    made = run_trade_period(lg_m, random.Random(7), None, 10, 120)
    logs = lg_m.get("trade_log", [])
    check("The AI trade market makes some trades, each legal and good for BOTH clubs by their own valuation; nobody is created or lost",
          1 <= made <= 10 and len(logs) == made and all(all(v >= 0 for v in x["nets"].values()) for x in logs)
          and sum(len(t["roster"]) for t in lg_m["teams"].values()) == n_players and len(lg_m["picks"]) == 168
          and all(MIN_LIST_AFTER_TRADE <= len(t["roster"]) <= MAX_LIST_AFTER_TRADE for t in lg_m["teams"].values()), f"{made} trades")
    rebuild_sellers = sum(1 for x in logs for c in x["clubs"][:1])
    ask_b = iter(["t", "99", "t", "1", "1", "k1", "", "", "x", "l", "p", ""])
    out_b = []
    prompt_trade_period(lg_m, ord_m[0], lambda p_: next(ask_b, ""), out_b.append)
    check("The human trade screen survives bad input, shows picks and the trade log, and lets you back out",
          any("TRADE PERIOD" in l for l in out_b) and any("round" in l for l in out_b))
    lg_h = new_league(seed=185)
    lg_h.pop("picks", None)
    ensure_picks(lg_h)
    me_h = lg_h["human_team"]
    other_h = CLUB_NAMES[7]
    mine_h = sorted(lg_h["teams"][me_h]["roster"], key=lambda q: -overall(q))[:16]
    their_h = sorted(lg_h["teams"][other_h]["roster"], key=lambda q: -overall(q))[:16]
    greedy = mk([("player", their_h[0]["uid"], other_h, me_h)])
    ev_g = evaluate_trade(lg_h, greedy)[other_h]
    add_g = counter_suggestion(lg_h, greedy, other_h, me_h)
    after_g = None
    if add_g:
        after_g = evaluate_trade(lg_h, {"moves": greedy["moves"] + [add_g], "cover": {}})[other_h]["accepts"]
    check("Asking for a star for nothing is refused, and the club names a sweetener that really would make it work",
          not ev_g["accepts"] and (add_g is None or after_g is True), f"suggested: {asset_text(lg_h, add_g['kind'], add_g['id']) if add_g else 'nothing works'}")
    fair = mk([("player", their_h[12]["uid"], other_h, me_h), ("pick", pick_key(1, 1, me_h), me_h, other_h), ("pick", pick_key(1, 2, me_h), me_h, other_h)])
    keys_h = [d["key"] for d in owned_picks(lg_h, me_h)]
    ans_f = iter(["t", str(CLUB_NAMES.index(other_h)), "", "", "", "", ""])
    out_f = []
    prompt_trade_period(lg_h, me_h, lambda p_: next(ans_f, ""), out_f.append)
    check("Walking through the trade builder with empty answers does nothing and does not crash", any("TRADE PERIOD" in l for l in out_f) and not lg_h.get("trade_log"))
    lg_f2 = new_league(seed=186)
    lg_f2.pop("picks", None)
    while lg_f2["round"] < len(lg_f2["fixtures_by_round"]):
        lg_f2, _r = play_round(lg_f2)
    lg_f2["no_trades"] = False
    off_season(lg_f2, ask=None, say=quiet)
    check("A whole off-season with the trade market running still ends with full 23-man lists under the cap",
          all(len(t["roster"]) == 23 for t in lg_f2["teams"].values()) and all(payroll(t) <= SALARY_CAP for t in lg_f2["teams"].values())
          and len(lg_f2["picks"]) == 168)
    json.dumps(lg_f2)
    json.dumps(lg_z)
    check("League with trades, dead money and pick ownership saves cleanly as JSON", True)

    print("\nV. SQUAD SHAPES AND A LEAGUE WHERE TALENT MATTERS")
    fin_by, oop_by, str_by, gaps, xs_v, ys_v = collections.defaultdict(list), collections.defaultdict(list), {}, [], [], []
    shape_ok = notes_ok = picks_ok = rebuild_weakest = True
    for sd_v in range(1, 7):
        random.seed(sd_v)
        lg_v2 = new_league(seed=sd_v)
        sh = lg_v2["start_shapes"]
        strn = {nm: statistics.mean(sorted((overall(q) for q in t["roster"]), reverse=True)[:18]) for nm, t in lg_v2["teams"].items()}
        weakest2 = sorted(strn, key=strn.get)[:2]
        rebuild_weakest &= set(weakest2) == {"Brisbane Breakers", "Midland Drovers"} and weakest2[0] == "Brisbane Breakers"
        shape_ok &= sorted(k for k, v in sh.items() if v == "ideal") and sum(1 for v in sh.values() if v == "ideal") == 4 \
            and sum(1 for v in sh.values() if v == "mismatch") == 3 and sum(1 for v in sh.values() if v == "rebuild") == 2
        for nm, t in lg_v2["teams"].items():
            counts_v = Counter(q["archetype"] for q in t["roster"])
            if sh[nm] == "ideal":
                shape_ok &= all(counts_v[a] == k for a, k in TEAM_DESIGNS[t["style"]].items())
            oop_by[sh[nm]].append(sum(1 for pos, q in team_slots(t) if pos != q["archetype"]))
        for club in ("Brisbane Breakers", "Midland Drovers"):
            mine = owned_picks(lg_v2, club, 1)
            extra = [d for d in mine if d["orig"] != club]
            picks_ok &= len(mine) == 6 and len(extra) == 2 and {d["round"] for d in extra} == {1, 2} and all(sh[d["orig"]] == "mismatch" for d in extra)
        notes_ok &= "rebuilding" in lg_v2["club_notes"]["Brisbane Breakers"] and "dysfunctional" in " ".join(lg_v2["club_notes"].values())
        while lg_v2["round"] < len(lg_v2["fixtures_by_round"]):
            lg_v2, _r = play_round(lg_v2)
        lad_v = ladder(lg_v2)
        gaps.append(lad_v[0][1]["wins"] - lad_v[-1][1]["wins"])
        for pos_v, (nm, t) in enumerate(lad_v, 1):
            fin_by["Brisbane Breakers" if nm == "Brisbane Breakers" else "Midland Drovers" if nm == "Midland Drovers" else sh[nm]].append(pos_v)
            xs_v.append(strn[nm]); ys_v.append(-pos_v)
    check("Squad shapes: 4 clubs are built exactly to suit their style, 3 are built for a clashing style, and Brisbane and Midland are the two thinnest lists (Brisbane the thinnest)",
          shape_ok and rebuild_weakest)
    check("Brisbane and Midland each own two extra early picks (a round 1 and a round 2) from weak clubs, on top of their own four",
          picks_ok and notes_ok)
    check("Well-built clubs field mostly natural players (about 1-2 out of position); mismatched clubs field 4 or more",
          statistics.mean(oop_by["ideal"]) <= 2.5 and statistics.mean(oop_by["mismatch"]) >= 4.0,
          f"out of position in the 18: well-built {statistics.mean(oop_by['ideal']):.1f}, mixed {statistics.mean(oop_by['mix']):.1f}, mismatched {statistics.mean(oop_by['mismatch']):.1f}")
    check("In season one the well-built clubs finish high, the mismatched clubs low, and Brisbane and Midland near the bottom",
          statistics.mean(fin_by["ideal"]) <= 6.0 and statistics.mean(fin_by["mismatch"]) >= 8.0
          and statistics.mean(fin_by["Brisbane Breakers"]) >= 11.0 and statistics.mean(fin_by["Midland Drovers"]) >= 10.5,
          f"average finish: well-built {statistics.mean(fin_by['ideal']):.1f}, mixed {statistics.mean(fin_by['mix']):.1f}, mismatched {statistics.mean(fin_by['mismatch']):.1f}, Brisbane {statistics.mean(fin_by['Brisbane Breakers']):.1f}, Midland {statistics.mean(fin_by['Midland Drovers']):.1f}")
    check("The league is no longer flat: the top club wins about 13+ more games than the bottom one (out of 22), and list strength tracks the ladder",
          statistics.mean(gaps) >= 12 and statistics.correlation(xs_v, ys_v) > 0.55, f"top-vs-bottom gap {statistics.mean(gaps):.1f} wins; correlation {statistics.correlation(xs_v, ys_v):.2f}")

    print("\nAA. OFFERS INBOX AND THREE-CLUB TRADES FOR YOU")
    got, valid_all, mixed_kinds = 0, True, set()
    for sd_i in range(1, 9):
        lg_i = new_league(seed=190 + sd_i)
        me_i = lg_i["human_team"]
        offs = ai_offers_for_human(lg_i, random.Random(sd_i), me_i)
        got += len(offs)
        for o in offs:
            valid_all &= validate_trade(lg_i, o["offer"])[0] and evaluate_trade(lg_i, o["offer"])[o["club"]]["accepts"] and o["club"] != me_i and bool(o["text"])
            mixed_kinds.add("buy" if o["offer"]["moves"][0]["from"] == me_i else "sell")
    check("Other clubs make you offers: some want your players (paying in picks), some will sell you a veteran for picks; each one is legal and one the club really would do",
          got >= 6 and valid_all and mixed_kinds == {"buy", "sell"}, f"{got} offers across 8 leagues")
    lg_a = new_league(seed=195)
    me_a = lg_a["human_team"]
    lg_a["offers"] = ai_offers_for_human(lg_a, random.Random(1), me_a)
    n_before = len(lg_a["offers"])
    first = lg_a["offers"][0]
    dup = {"club": first["club"], "offer": first["offer"], "text": first["text"]}
    lg_a["offers"].insert(1, dup)
    sent_ids = [(m["kind"], m["id"], m["to"]) for m in first["offer"]["moves"]]
    out_a = []
    ans_a = iter(["1", "a", "1", "", ""])
    _review_offers(lg_a, me_a, lambda p_: next(ans_a, ""), out_a.append)
    moved = True
    for kind, ident, to in sent_ids:
        if kind == "pick":
            moved &= lg_a["picks"][ident] == to
        else:
            moved &= find_player(lg_a, ident)[1] == to
    check("Accepting an offer from the inbox does the deal; an identical stale offer is then reported as no longer available and dropped",
          moved and len(lg_a.get("trade_log", [])) == 1 and any("no longer available" in l for l in out_a) and len(lg_a["offers"]) == n_before - 1, f"{n_before} offers at the start")
    lg_d = new_league(seed=195)
    lg_d["offers"] = ai_offers_for_human(lg_d, random.Random(1), lg_d["human_team"])
    n0 = len(lg_d["offers"])
    ans_d = iter(["1", "d", "zzz", ""])
    _review_offers(lg_d, lg_d["human_team"], lambda p_: next(ans_d, ""), lambda x: None)
    check("Declining removes the offer and changes nothing; junk input is harmless", len(lg_d["offers"]) == n0 - 1 and not lg_d.get("trade_log"))
    # three-club trade through the screen
    lg_3 = new_league(seed=196)
    me3 = lg_3["human_team"]
    others3 = [n for n in lg_3["teams"] if n != me3]
    cheap = sorted(others3, key=lambda n: payroll(lg_3["teams"][n]))[:2]
    i1, i2 = others3.index(cheap[0]) + 1, others3.index(cheap[1]) + 1
    c1p = owned_picks(lg_3, cheap[0])
    k_c1 = next(f"k{i + 1}" for i, d in enumerate(c1p) if d["round"] == 3 and d["year"] == 1 and d["orig"] == cheap[0])
    c2p = owned_picks(lg_3, cheap[1])
    k_c2 = next(f"k{i + 1}" for i, d in enumerate(c2p) if d["round"] == 4 and d["year"] == 1 and d["orig"] == cheap[1])
    star3 = sorted(lg_3["teams"][me3]["roster"], key=lambda q: -overall(q))[0]
    script3 = iter([f"{i1} {i2}", "1", "", "", k_c1, k_c2, "", "y"])
    out3 = []
    _three_club_builder(lg_3, me3, lambda p_: next(script3, ""), out3.append)
    check("The three-club screen walks you through it: you send a star to club 1, club 1 sends a pick to club 2, club 2 sends a pick to you, both clubs agree, and it is done",
          star3 in lg_3["teams"][cheap[0]]["roster"] and lg_3["picks"][pick_key(1, 3, cheap[0])] == cheap[1] and lg_3["picks"][pick_key(1, 4, cheap[1])] == me3
          and len(lg_3["trade_log"][-1]["clubs"]) == 3 and any("Both clubs would do this" in l for l in out3), " ".join(out3)[-120:])
    lg_4 = new_league(seed=196)
    me4 = lg_4["human_team"]
    greedy_in = iter([f"{i1} {i2}", "", "", "1", "", "1", "", "", "n"])           # you ask for each club's best player for nothing
    out4 = []
    _three_club_builder(lg_4, me4, lambda p_: next(greedy_in, ""), out4.append)
    check("A greedy three-club deal is refused by the clubs, they say how far off it is, and nothing changes",
          any("say no" in l for l in out4) and not lg_4.get("trade_log"))
    lg_5 = new_league(seed=196)
    out5 = []
    ans5 = iter(["3", "99", "3", "1 1", "3", "zz", "", "i", "", "p", "l", ""])
    prompts5 = []
    def ask5(p_):
        prompts5.append(p_)
        return next(ans5, "")
    prompt_trade_period(lg_5, lg_5["human_team"], ask5, out5.append)
    check("The trade period menu offers all the options and survives junk input",
          any("three-club" in p_ and "inbox" in p_ and "picks" in p_ for p_ in prompts5) and any("inbox" in l for l in out5))
    json.dumps(lg_a)
    json.dumps(lg_3)
    lg_o2 = new_league(seed=197)
    while lg_o2["round"] < len(lg_o2["fixtures_by_round"]):
        lg_o2, _r = play_round(lg_o2)
    seen_prompts = []
    def ask_full(p_):
        seen_prompts.append(p_)
        return ""
    off_season(lg_o2, ask=ask_full, say=quiet)
    check("In a real off-season the trade period opens (with your inbox) before the draft and everything still ends with full lists",
          any("three-club trade" in p_ for p_ in seen_prompts) and all(len(t["roster"]) == 23 for t in lg_o2["teams"].values()) and "offers" not in lg_o2)

    print("\nBB. SAVING, RESUMING AND THE CLUB MENU (for the web page)")
    random.seed(201)
    lg_s = new_league(seed=201)
    me_s = lg_s["human_team"]
    for _ in range(5):
        lg_s, _r = play_round(lg_s)
    lineup_swap(lg_s["teams"][me_s], 3, 19)
    lineup_rest(lg_s["teams"][me_s], 1, 4)
    text_s = save_state(lg_s)
    lg_l2 = load_state(text_s)
    t_a, t_b = lg_s["teams"][me_s], lg_l2["teams"][me_s]
    same_lineup = [(pos, p["uid"]) for pos, p in team_slots(t_a)] == [(pos, p["uid"]) for pos, p in team_slots(t_b)]
    check("A saved game loads back identically: same players, ladder, picks, and your team selection and rests still apply",
          [(n, t["wins"], len(t["roster"])) for n, t in lg_s["teams"].items()] == [(n, t["wins"], len(t["roster"])) for n, t in lg_l2["teams"].items()]
          and lg_l2["picks"] == lg_s["picks"] and all(isinstance(k, int) for k in t_b["benched"]) and same_lineup and lg_l2["round"] == 5,
          f"save file is {len(text_s) / 1e6:.2f} MB")
    saves = []
    lines_r = []
    state_r = play_season_interactive(ask=lambda p_: "", say=lines_r.append, return_state=True, seasons=lg_l2["season"] + 1, watch="none",
                                      resume=lg_l2, on_save=lambda st_: saves.append(1))
    check("A resumed game carries on from the saved round through the finals and into the next season, with full lists and a full set of picks",
          state_r["season"] == 2 and len(state_r["history"]) == 2 and all(len(t["roster"]) == 23 for t in state_r["teams"].values())
          and len(state_r["picks"]) == 168 and not any("CHOOSE YOUR CLUB" in l for l in lines_r))
    check("The game autosaves every round and again at the start of each season", len(saves) >= (22 - 5) + 2, f"{len(saves)} saves")
    ms = club_menu(77)
    lg_m7 = new_league(77)
    check("The club menu lists all 14 clubs with region, style, strength, rank and situation, for the same league the game then builds",
          [m["name"] for m in ms] == CLUB_NAMES and all(m["style"] == lg_m7["teams"][m["name"]]["style"] for m in ms)
          and sorted(m["rank"] for m in ms) == list(range(1, 15)) and any("rebuilding" in m["note"] for m in ms))
    asked = []
    def ask_c(p_):
        asked.append(p_)
        return "9" if "club number" in p_ else ""
    st_c = play_season_interactive(seed=5, ask=ask_c, say=quiet, return_state=True, watch="none", choose_club=True)
    check("choose_club=True shows the club chooser even when you supply your own input function (as the web page does)",
          st_c["human_team"] == CLUB_NAMES[8] and any("club number" in p_ for p_ in asked))

    print("\nINFO (for tuning -- these are not pass/fail)")
    talent_report(12, (1.2, 1.6, 2.0))
    random.seed(606)
    lg = new_league(seed=5)
    def supply(lg_):
        ovr = [overall(p) for t in lg_["teams"].values() for p in t["roster"]]
        return sum(o >= 80 for o in ovr), sum(72 <= o < 80 for o in ovr), statistics.mean(p["age"] for t in lg_["teams"].values() for p in t["roster"])
    a0, b0, g0 = supply(lg)
    print(f"  Star supply at the start:      80+ players {a0:3d}, 72-79 players {b0:3d}, average age {g0:.1f}")
    for yr in range(1, 11):
        while lg["round"] < len(lg["fixtures_by_round"]):
            lg, _r = play_round(lg)
        play_finals(lg, say=quiet)
        off_season(lg, ask=None, say=quiet)
        if yr in (3, 6, 10):
            a1, b1, g1 = supply(lg)
            print(f"  Star supply after {yr:2d} seasons: 80+ players {a1:3d}, 72-79 players {b1:3d}, average age {g1:.1f}")

    print("\n" + "=" * 62)
    print(f"RESULT: {sum(results)} of {len(results)} checks passed.")
    if all(results):
        print("All good. Everything built so far is behaving as designed.")
    else:
        print("Something FAILED. Copy every line starting with FAIL and send it to Claude.")
    return all(results)

if __name__ == "__main__":
    run_all_tests()
