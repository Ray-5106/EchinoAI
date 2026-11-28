"""Transparent WHO-IWGE (2003) staging rules. Owner: Monish.

Every decision records which rule fired and why, so the doctor can audit it.
"""

STAGES = ["CL", "CE1", "CE2", "CE3a", "CE3b", "CE4", "CE5"]
PHASE = {"CL": "undetermined", "CE1": "active", "CE2": "active", "CE3a": "transitional",
         "CE3b": "transitional", "CE4": "inactive", "CE5": "inactive"}

# Which signs tell each pair of neighbouring stages apart (used for "what's missing")
DISCRIMINATORS = {
    "CL": ["wall_visible", "hydatid_sand", "serology_positive"],
    "CE1": ["wall_visible", "hydatid_sand", "daughter_cysts", "detached_membrane"],
    "CE2": ["daughter_cysts", "solid_matrix", "detached_membrane"],
    "CE3a": ["detached_membrane", "daughter_cysts", "solid_matrix"],
    "CE3b": ["daughter_cysts", "solid_matrix", "ball_of_wool"],
    "CE4": ["ball_of_wool", "daughter_cysts", "calcification"],
    "CE5": ["calcification", "ball_of_wool"],
}


def _p(signs, name):
    return signs[name]["value"] == "present"


def _a(signs, name):
    return signs[name]["value"] == "absent"


def _u(signs, name):
    return signs[name]["value"] == "unknown"


def stage_by_rules(signs):
    """Return dict: stage, candidates (ordered), phase, confidence, fired_rules, missing, conflicts."""
    fired, conflicts = [], []
    P = lambda n: _p(signs, n)

    if P("calcification") and not P("daughter_cysts"):
        if P("ball_of_wool") or P("solid_matrix"):
            stage, cands = "CE5", ["CE5", "CE4"]
            fired.append("calcification + heterogeneous/solid content -> CE5 (partial calcification can be CE4)")
        else:
            stage, cands = "CE5", ["CE5"]
            fired.append("calcified wall/content -> CE5 (inactive)")
    elif P("ball_of_wool") and not P("daughter_cysts"):
        stage, cands = "CE4", ["CE4"]
        fired.append("heterogeneous degenerative / ball-of-wool content, no daughter cysts -> CE4 (inactive)")
        if _u(signs, "daughter_cysts"):
            cands = ["CE4", "CE3b"]
    elif P("daughter_cysts") and (P("solid_matrix") or P("ball_of_wool")):
        stage, cands = "CE3b", ["CE3b"]
        fired.append("daughter cysts within solid/echogenic matrix -> CE3b (transitional)")
    elif P("detached_membrane"):
        stage, cands = "CE3a", ["CE3a"]
        fired.append("detached laminated membrane (water-lily) -> CE3a (transitional)")
        if P("daughter_cysts"):
            cands = ["CE3a", "CE3b", "CE2"]
            conflicts.append("detached membrane AND daughter cysts reported")
    elif P("daughter_cysts"):
        stage, cands = "CE2", ["CE2"]
        fired.append("multivesicular / daughter cysts (honeycomb, rosette) -> CE2 (active)")
        if _u(signs, "solid_matrix"):
            cands = ["CE2", "CE3b"]
    elif P("septations") and not P("anechoic"):
        stage, cands = "CE2", ["CE2", "CE3b", "CL"]
        fired.append("internal septations only (weak sign) -> probable CE2")
    elif P("anechoic") and (P("wall_visible") or P("hydatid_sand")):
        stage, cands = "CE1", ["CE1"]
        fired.append("anechoic unilocular cyst + " + ("visible wall/double-line" if P("wall_visible") else "hydatid sand")
                     + " -> CE1 (active)")
    elif P("anechoic"):
        stage, cands = "CL", ["CL", "CE1"]
        fired.append("anechoic cyst without pathognomonic signs -> CL (undetermined; needs follow-up/serology)")
        if P("serology_positive"):
            cands = ["CE1", "CL"]
            stage = "CE1"
            fired.append("positive serology raises likelihood of CE1")
    else:
        stage, cands = None, list(STAGES)
        fired.append("no WHO-defining sign found in the data")

    # conflict checks
    if P("calcification") and P("daughter_cysts"):
        conflicts.append("calcification AND daughter cysts reported")
        if stage is not None and "CE3b" not in cands:
            cands.append("CE3b")
    if P("anechoic") and (P("ball_of_wool") or P("solid_matrix")):
        conflicts.append("anechoic content AND solid/degenerative content reported")

    # missing discriminators for the candidate stages
    missing = []
    for c in cands[:3]:
        for d in DISCRIMINATORS.get(c, []):
            if _u(signs, d) and d not in missing:
                missing.append(d)

    hedged = any(signs[n]["hedged"] for n in signs if isinstance(signs[n], dict) and signs[n].get("value") == "present")
    if stage is None:
        confidence = "insufficient"
    elif len(cands) == 1 and not conflicts and not hedged:
        confidence = "high"
    elif conflicts or len(cands) > 2:
        confidence = "low"
    else:
        confidence = "medium"

    return {"stage": stage, "candidates": cands, "phase": PHASE.get(stage, "undetermined"),
            "confidence": confidence, "fired_rules": fired, "missing": missing, "conflicts": conflicts,
            "hedged": hedged}


def rule_distribution(result):
    """Turn the rule result into a probability vector over STAGES for fusion."""
    conf_mass = {"high": 0.85, "medium": 0.6, "low": 0.4, "insufficient": 0.0}[result["confidence"]]
    probs = {s: 0.0 for s in STAGES}
    cands = result["candidates"]
    if result["stage"] is None:
        return {s: 1.0 / len(STAGES) for s in STAGES}
    probs[result["stage"]] += conf_mass
    rest = [c for c in cands if c != result["stage"]]
    spread = (1 - conf_mass)
    if rest:
        for c in rest:
            probs[c] += spread * 0.8 / len(rest)
        for s in STAGES:
            probs[s] += spread * 0.2 / len(STAGES)
    else:
        for s in STAGES:
            probs[s] += spread / len(STAGES)
    tot = sum(probs.values())
    return {s: v / tot for s, v in probs.items()}
