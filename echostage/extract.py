"""Text + structured fields -> WHO signs with evidence spans.

Output contract (agreed in PLAN.md):
signs[name] = {"value": "present"|"absent"|"unknown", "evidence": str|None,
               "span": [start, end]|None, "hedged": bool, "label": str}
plus signs["size_cm"], signs["location"], signs["is_complicated"] (bool)
"""
import re
from .lexicon import SIGNS, NEG_BEFORE, NEG_AFTER, HEDGE, LOCATIONS

_NEG_B = [re.compile(p, re.I) for p in NEG_BEFORE]
_NEG_A = [re.compile(p, re.I) for p in NEG_AFTER]
_HEDGE = [re.compile(p, re.I) for p in HEDGE]
_SIGN_RE = {k: [re.compile(p, re.I) for p in pats] for k, (_, pats) in SIGNS.items()}
_SIZE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:(?:x|×|\*|by)\s*(\d+(?:\.\d+)?)\s*)?(?:(?:x|×|\*|by)\s*(\d+(?:\.\d+)?)\s*)?(cm|mm)\b", re.I)
_SENT_SPLIT = re.compile(r"(?<=[.;\n])")

SIGN_NAMES = list(SIGNS.keys())


def _sentence_bounds(text, pos):
    start = max(text.rfind(".", 0, pos), text.rfind(";", 0, pos), text.rfind("\n", 0, pos)) + 1
    ends = [i for i in (text.find(".", pos), text.find(";", pos), text.find("\n", pos)) if i != -1]
    end = min(ends) if ends else len(text)
    return start, end


def _negated(text, m):
    s_start, _ = _sentence_bounds(text, m.start())
    before = text[max(s_start, m.start() - 60):m.start()]
    # a "but"/"however" between cue and match breaks negation scope
    before = re.split(r"\b(?:but|however|although|though)\b", before, flags=re.I)[-1]
    if any(r.search(before) for r in _NEG_B):
        return True
    after = text[m.end():m.end() + 40]
    return any(r.search(after) for r in _NEG_A)


def _hedged(text, m):
    s_start, s_end = _sentence_bounds(text, m.start())
    sent = text[s_start:s_end]
    return any(r.search(sent) for r in _HEDGE)


def extract_size_cm(text):
    best = None
    for m in _SIZE_RE.finditer(text):
        nums = [float(x) for x in m.groups()[:3] if x]
        val = max(nums)
        if m.group(4).lower() == "mm":
            val /= 10.0
        if 0.3 <= val <= 40:
            best = val if best is None else max(best, val)
    return best


def extract_location(text):
    for loc, pats in LOCATIONS.items():
        for p in pats:
            if re.search(p, text, re.I):
                return loc
    return None


def extract_signs(text, fields=None):
    """Return the signs dict. `fields` (optional) can override: size_cm, location, complicated,
    serology ('positive'/'negative'), or any sign name -> 'present'/'absent'."""
    text = text or ""
    fields = fields or {}
    signs = {}
    for name in SIGN_NAMES:
        label = SIGNS[name][0]
        found_pos, found_neg = None, None
        for rx in _SIGN_RE[name]:
            for m in rx.finditer(text):
                if _negated(text, m):
                    found_neg = found_neg or m
                else:
                    found_pos = found_pos or m
            if found_pos:
                break
        if found_pos:
            m = found_pos
            s0, s1 = _sentence_bounds(text, m.start())
            signs[name] = {"value": "present", "evidence": text[s0:s1].strip(), "match": m.group(0),
                           "span": [m.start(), m.end()], "hedged": _hedged(text, m), "label": label, "source": "text"}
        elif found_neg:
            m = found_neg
            s0, s1 = _sentence_bounds(text, m.start())
            signs[name] = {"value": "absent", "evidence": text[s0:s1].strip(), "match": m.group(0),
                           "span": [m.start(), m.end()], "hedged": False, "label": label, "source": "text"}
        else:
            signs[name] = {"value": "unknown", "evidence": None, "match": None, "span": None,
                           "hedged": False, "label": label, "source": None}

    # structured overrides win (they come from a form the doctor filled)
    for name in SIGN_NAMES:
        v = fields.get(name)
        if v in ("present", "absent"):
            signs[name].update({"value": v, "evidence": f"Structured field: {name} = {v}", "span": None,
                                "hedged": False, "source": "field"})
    ser = fields.get("serology")
    if ser in ("positive", "negative"):
        signs["serology_positive"].update({"value": "present" if ser == "positive" else "absent",
                                           "evidence": f"Structured field: serology = {ser}", "source": "field"})

    size = fields.get("size_cm")
    signs["size_cm"] = float(size) if size not in (None, "", 0) else extract_size_cm(text)
    signs["location"] = fields.get("location") or extract_location(text)
    comp = fields.get("is_complicated")
    if comp is not None:
        signs["complicated"].update({"value": "present" if comp else "absent",
                                     "evidence": f"Structured field: complicated = {bool(comp)}", "source": "field"})
    signs["is_complicated"] = signs["complicated"]["value"] == "present"
    return signs


def sign_vector(signs):
    """Numeric vector for ML / Hopfield: present=+1, absent=-1, unknown=0 (hedged present=+0.5)."""
    vec = []
    for name in SIGN_NAMES:
        s = signs[name]
        if s["value"] == "present":
            vec.append(0.5 if s.get("hedged") else 1.0)
        elif s["value"] == "absent":
            vec.append(-1.0)
        else:
            vec.append(0.0)
    size = signs.get("size_cm")
    vec.append(0.0 if size is None else min(size, 20) / 20.0)
    vec.append(1.0 if size is None else 0.0)
    return vec
