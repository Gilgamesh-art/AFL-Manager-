"""
AFL SIM -- ALL-IN-ONE FILE (version 17: + the cap locks at final lodgement; you choose who to cut)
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
import itertools
import re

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
def make_rookie(rng, style_target, draft_pick_number=10, class_quality=0):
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
    if rng.random() < 0.65:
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
    "Tagging": "Role", "Rotational Midfield": "Role", "Swingman": "Role",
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
    "Tagging": {s: 0 for s in STYLES}, "Rotational Midfield": {s: 0 for s in STYLES}, "Swingman": {s: 0 for s in STYLES},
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

def select_slots(roster, style, forced=None):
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
    pairs = sorted(((table[j][pos], i, j) for i, pos in enumerate(slots) if i not in used_s
                    for j in range(len(roster)) if j not in used_p), reverse=True)
    for val, i, j in pairs:
        if i in used_s or j in used_p:
            continue
        assigned[i] = roster[j]
        used_s.add(i)
        used_p.add(j)
        if len(used_s) == len(slots):
            break
    return [(slots[i], assigned[i]) for i in range(len(slots))]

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

def line_skill(slots, event, line):
    shares = LINE_SHARE[line]
    num = den = 0.0
    for pos, p in slots:
        sh = shares.get(pos, 0) * EVENT_POS_BOOST.get((event, pos), 1.0)
        if sh:
            recipe = RECIPE_BY_POS.get((event, pos), CONTEST_RECIPES[(event, line)])
            num += sh * contest_skill(p, pos, recipe)
            den += sh
    return num / den if den else 50.0

TALENT_K = 1.6      # modifier points per rating point of line difference
TALENT_CAP = 12     # the most a talent edge can be worth in any one contest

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

def compute_talent_edges(home_lineup, away_lineup):
    h, a = as_slots(home_lineup), as_slots(away_lineup)
    edges = {}
    for et, lines in TALENT_EVENT_LINES.items():
        raw = sum(w * (line_skill(h, et, line) - line_skill(a, et, line)) for line, w in lines.items())
        edges[et] = max(-TALENT_CAP, min(TALENT_CAP, TALENT_K * raw))
    return edges

def compute_shot_edge(home_lineup, away_lineup):
    """Better finishers (Goal Sense, Kicking, IQ in the forward line) convert more of their chances."""
    h, a = as_slots(home_lineup), as_slots(away_lineup)
    diff = line_skill(h, "finish", "Forward") - line_skill(a, "finish", "Forward")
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

def make_player_at_grade(rng, p, grade, avg_age):
    """Turns a freshly made player into a current A/B/C-grade player of a sensible age, keeping ageing consistent."""
    lo, hi = GRADE_BANDS[grade]
    if p.get("utility"):
        lo, hi = 57, 72
    target = rng.triangular(lo, hi, lo + (hi - lo) * 0.35)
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

def make_squad(rng, style, profile):
    a = max(0, profile[0] + rng.choice([-1, 0, 0, 1]))      # light variation so no club copies a real shape
    b = max(0, profile[1] + rng.choice([-1, 0, 0, 1]))
    squad = []
    for g in ["A"] * a + ["B"] * b + ["C"] * (23 - a - b):
        p = make_rookie(rng, style, draft_pick_number=rng.randint(1, 18))
        if g == "C" and rng.random() < 0.10:
            make_utility(rng, p)
        squad.append(make_player_at_grade(rng, p, g, profile[4]))
    return squad

N_CLUBS = 14
# How many clubs each region gets. 14 is the default league; 12 and 16 are ready for smaller or expansion-pack leagues.
REGION_PLANS = {
    12: ["Vic"] * 4 + ["SA"] * 2 + ["WA"] * 2 + ["Sydney", "Brisbane", "Canberra", "Tasmania"],
    14: ["Vic"] * 6 + ["SA"] * 2 + ["WA"] * 2 + ["Sydney", "Brisbane", "Canberra", "Tasmania"],
    16: ["Vic"] * 8 + ["SA"] * 2 + ["WA"] * 2 + ["Sydney", "Brisbane", "Canberra", "Tasmania"],
}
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
    rng.shuffle(regions)
    for i, style in enumerate((STYLES * 4)[:n_clubs]):            # clubs cycle through the six styles
        name = f"Team {i + 1}"
        region = regions[i]
        roster = make_squad(rng, style, profiles[i])
        give_contracts(roster, rng)
        teams[name] = {"style": style, "roster": roster, "seasons_under_style": rng.randint(1, 6),
                       "seasons_faced": {}, "region": region, "crowd_base": round(rng.uniform(*REGION_CROWD[region][0]), 2),
                       "crowd_loyalty": round(rng.uniform(*REGION_CROWD[region][1]), 2),
                       "environment": round(rng.uniform(0.85, 1.15), 2),
                       "forced_slots": [], "coach_dev": round(rng.uniform(0.7, 1.3), 2), "facilities": round(rng.uniform(0.8, 1.2), 2),
                       "finishes": [], "modifiers": choose_ai_modifiers(style, rng), "training_plan": None,
                       "wins": 0, "losses": 0, "draws": 0, "played": 0, "PF": 0, "PA": 0}
    rounds = build_season(list(teams.keys()), rng, games)
    return {"teams": teams, "fixtures_by_round": rounds, "round": 0, "human_team": "Team 1",
            "seed": seed, "season": 1, "history": [], "n_clubs": n_clubs, "games": games}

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
    home_slots = select_slots(home["roster"], home["style"], home.get("forced_slots"))
    away_slots = select_slots(away["roster"], away["style"], away.get("forced_slots"))
    home_zones = baseline_zone_counts(count_positions(home_slots))
    away_zones = baseline_zone_counts(count_positions(away_slots))
    standard_base = baseline_zone_counts(STANDARD_18)
    edges = compute_talent_edges(home_slots, away_slots)
    record_games(home_slots)
    record_games(away_slots)
    return simulate_match(modifier, home_zones, away_zones, standard_base, standard_base, talent_edges=edges,
                          shot_edge=compute_shot_edge(home_slots, away_slots))

def play_round(state, human_modifiers=None):
    rnd = state["round"]
    if rnd >= len(state["fixtures_by_round"]):
        return state, None
    results = []
    for home_name, away_name in state["fixtures_by_round"][rnd]:
        home, away = state["teams"][home_name], state["teams"][away_name]
        hp, ap = simulate_fixture(state, home_name, away_name, human_modifiers)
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
def finals_match(state, home_name, away_name, get_mods, neutral=False):
    mods = get_mods(home_name, away_name) if state["human_team"] in (home_name, away_name) else []
    hp, ap = simulate_fixture(state, home_name, away_name, mods, neutral=neutral)
    extra = False
    if hp == ap:                      # finals can't end level: placeholder for extra time
        extra = True
        if random.random() < 0.5: hp += 1
        else:                     ap += 1
    winner = home_name if hp > ap else away_name
    return winner, hp, ap, extra

def play_finals(state, get_mods=None, say=print):
    """Top-6 finals. Week 1: 3v6 and 4v5 (top 2 get a bye). Week 2: 1st and 2nd play the survivors.
    Week 3: Grand Final at a neutral ground. get_mods(home, away) is asked only for the human's matches."""
    get_mods = get_mods or (lambda home, away: [])
    order = [name for name, t in ladder(state)][:6]
    seed = {name: i + 1 for i, name in enumerate(order)}
    matches = []

    def run(label, a, b, neutral=False):
        winner, hp, ap, extra = finals_match(state, a, b, get_mods, neutral)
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
    return sum(p.get("salary", MIN_SALARY) for p in team["roster"])

def willingness(p, team, n_clubs, staying=False):
    """How likely a player is to sign with (or stay at) a club: success, facilities and, for staying, loyalty."""
    fin = team.get("finishes", [])
    success = 0.5 if not fin else 1 - (fin[-1] - 1) / max(1, n_clubs - 1)
    w = 0.40 + 0.35 * success + 0.5 * (team.get("facilities", 1.0) - 1.0)
    if staying:
        w += 0.03 * min(p.get("years_at_club", 0), 8)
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
    expiring = {}
    for nm in order:
        for p in teams[nm]["roster"]:
            p["contract_years"] = p.get("contract_years", 1) - 1
            p["years_at_club"] = p.get("years_at_club", 0) + 1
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
    needs = {nm: 23 - len(teams[nm]["roster"]) for nm in order}
    class_pool = make_draft_class(rng, max(5 * n, sum(needs.values()) + 12))
    drafted_by = {nm: [] for nm in order}
    pick_no = 0
    for _round in range(max(needs.values(), default=0)):
        for nm in reversed(order):
            if needs[nm] > len(drafted_by[nm]) and class_pool:
                prospect = max(class_pool, key=lambda q: q["scouted"])
                class_pool.remove(prospect)
                pick_no += 1
                prospect["draft_pick"] = pick_no
                drafted_by[nm].append((pick_no, prospect))
    for nm in order:
        while len(teams[nm]["roster"]) + len(drafted_by[nm]) < 23:
            pick_no += 1
            filler = make_draft_class(rng, 1)[0]
            filler["draft_pick"] = pick_no
            drafted_by[nm].append((pick_no, filler))
        for pk, r in drafted_by[nm]:
            set_contract(r, rookie_salary(pk), 3)
            r["years_at_club"] = 0
            teams[nm]["roster"].append(r)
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

def prompt_modifiers(style, ask, say):
    say("  Pick up to 2 tactical modifiers (number of each, e.g. 1 or 2,5):")
    for i, name in enumerate(MODIFIER_NAMES, 1):
        say(f"   {i:2d}. {name:20s} [{MODIFIER_CATEGORY[name]:10s}] fit with your style: {MODIFIER_SYNERGY[name][style]:+d}")
    mods = []
    for attempt in range(3):
        parsed = parse_modifier_choice(ask("  Your choice (Enter for none): "), MODIFIER_NAMES)
        if parsed is not None:
            mods = parsed
            break
        say("  Sorry, didn't understand. Type numbers from the list (max 2), or just press Enter.")
    if modifiers_conflict(mods):
        say(f"  WARNING: {mods[0]} and {mods[1]} clash -- 10 point penalty!")
    say(f"  You chose: {', '.join(mods) if mods else 'no modifiers'}")
    return mods

def play_home_and_away(state, ask, say):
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
        mods = prompt_modifiers(my["style"], ask, say)
        state, results = play_round(state, human_modifiers=mods)
        say(f"  --- Round {rnd + 1} results ---")
        for h, hp, a, ap in results:
            mark = ">>" if me in (h, a) else "  "
            say(f"  {mark} {h} {hp} -- {a} {ap}")
        say(f"  Your record: {my['wins']}-{my['losses']}-{my['draws']} (W-L-D)")
    return state

def play_season_interactive(seed=None, human_style=None, ask=input, say=print, return_state=False, seasons=1):
    """PLAY. Each round you pick up to 2 tactical modifiers. After round 11 come the finals; with
    seasons=2 or more there is an off-season (ageing, retirements, draft, style decision) between seasons."""
    if seed is None:
        seed = random.randrange(100000)
    state = new_league(seed)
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
    while True:
        say("")
        say(f"################  SEASON {state['season']}  ################")
        play_home_and_away(state, ask, say)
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

        result = play_finals(state, get_mods, say)
        say(f"PREMIERS: {result['premier']}   (runner-up: {result['runner_up']})")
        if result["premier"] == me:
            say("YOU WON THE FLAG!")
        state["history"].append({"season": state["season"], "premier": result["premier"],
                                 "human_position": position, "human_record": record,
                                 "human_style": style_this_season})
        if state["season"] >= seasons:
            break
        off_season(state, ask, say)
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
                  for t in lg_t["teams"].values() for p in t["roster"])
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
    mix_p = lg_m["teams"]["Team 1"]["roster"][-1]
    set_mix_in(lg_m, "Team 1", mix_p["uid"], "Inside Mid")
    random.seed(61)
    hp_m, ap_m = simulate_fixture(lg_m, "Team 1", "Team 2")
    t1 = lg_m["teams"]["Team 1"]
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
    lg_s["teams"]["Team 2"]["modifiers"] = ["Flooding"]
    lg_s["teams"]["Team 3"]["modifiers"] = []
    rec = {}
    real_cm = globals()["compute_match_modifier_v2"]
    def spy(*a, **k):
        rec["args"] = a
        return real_cm(*a, **k)
    globals()["compute_match_modifier_v2"] = spy
    try:
        random.seed(91)
        simulate_fixture(lg_s, "Team 2", "Team 3")
        ai_home = rec["args"][10]
        simulate_fixture(lg_s, "Team 3", "Team 1", ["Tagging"])
        human_away = rec["args"][11]
        simulate_fixture(lg_s, "Team 3", "Team 1")
        human_none = rec["args"][11]
    finally:
        globals()["compute_match_modifier_v2"] = real_cm
    check("AI clubs use their own chosen tactics in matches; the human's tactics come only from the human",
          ai_home == ["Flooding"] and human_away == ["Tagging"] and human_none == [])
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
          all(0.5 * SALARY_CAP < x <= SALARY_CAP for x in pays)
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
    pb = min(lg_q["teams"]["Team 5"]["roster"], key=lambda p: p["age"])
    set_contract(pb, 400, 3, "back")
    before_sal, before_len = pb["salary"], len(pb["schedule"])
    random.seed(99)
    off_season(lg_q, ask=None, say=quiet)
    found = next((p for t in lg_q["teams"].values() for p in t["roster"] if p["uid"] == pb["uid"]), None)
    check("Each off-season a contract moves to its next year's figure (a back-loaded deal's pay rises)",
          found is not None and len(found["schedule"]) == before_len - 1 and found["salary"] > before_sal,
          f"${before_sal:,.0f}k -> ${found['salary']:,.0f}k" if found else "player not found")
    lg_s2 = new_league(seed=100)
    for p in lg_s2["teams"]["Team 5"]["roster"]:
        p["schedule"], p["salary"], p["contract_years"], p["shape"] = [300, 450], 300, 2, "back"
    random.seed(100)
    off_season(lg_s2, ask=None, say=quiet)
    t5 = lg_s2["teams"]["Team 5"]
    check("A club whose back-loaded deals push it over the cap is forced to shed its most overpaid players",
          payroll(t5) <= SALARY_CAP and len(t5["roster"]) == 23, f"payroll ${payroll(t5):,.0f}k after the squeeze")
    lg_t3 = new_league(seed=101)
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
    t_a = lg_a["teams"]["Team 5"]
    dead = sorted(t_a["roster"], key=lambda p: overall(p))[len(t_a["roster"]) // 2]
    for p in t_a["roster"]:
        set_contract(p, 340, 3)
    set_contract(dead, 1800, 3)
    random.seed(104)
    off_season(lg_a, ask=None, say=quiet)
    t_a2 = lg_a["teams"]["Team 5"]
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
