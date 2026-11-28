"""WHO-IWGE sign lexicon for hydatid cyst (cystic echinococcosis) reports.

Each sign maps to regex patterns.
Add synonyms here as you see real report wording.
"""

# Ordered: (sign_name, human label, [regex patterns])
SIGNS = {
    "anechoic": ("Anechoic / unilocular fluid content", [
        r"\banechoic\b", r"\bunilocular\b", r"\bsimple[- ]appearing cyst\b", r"\bclear fluid\b",
        r"\buniform(?:ly)? (?:anechoic|hypoechoic) content\b", r"\bfluid[- ]filled\b", r"\bthin[- ]walled cyst\b",
        # CT / MRI equivalents of a simple fluid content
        r"\bfluid[- ](?:attenuation|density|signal)\b", r"\bwater[- ](?:attenuation|density)\b",
        r"\bhypo(?:dense|attenuating) (?:unilocular )?cyst(?:ic lesion)?\b",
        r"\b(?:homogeneous(?:ly)? )?T2[- ]hyperintense (?:fluid|content|unilocular cyst)\b", r"\bT1[- ]hypointense,? T2[- ]hyperintense\b",
    ]),
    "wall_visible": ("Visible cyst wall / double-line sign", [
        r"\bdouble[- ]?line(?: sign)?\b", r"\bdouble[- ]?contour\b", r"\b(?:visible|distinct|well[- ]defined|thick|echogenic) (?:cyst )?wall\b",
        r"\bwall (?:is )?(?:clearly )?(?:visible|seen|appreciated)\b", r"\blaminated (?:layer|wall)\b",
        # MRI: low-signal pericyst rim ("rim sign"); CT: enhancing / hyperdense wall
        r"\b(?:T2[- ])?hypointense (?:rim|wall|capsule)\b", r"\brim sign\b", r"\blow[- ]signal (?:rim|wall|capsule)\b",
        r"\b(?:thin |thick )?enhancing (?:rim|wall)\b", r"\bdouble[- ]wall(?: sign)?\b",
    ]),
    "hydatid_sand": ("Hydatid sand / snowflake sign", [
        r"\bhydatid sand\b", r"\bsnow[- ]?flake(?: sign)?\b", r"\bfalling snow\b", r"\bmobile echogenic (?:foci|particles|debris)\b",
        r"\bdependent (?:hyperdense |hyperattenuating |echogenic )?(?:debris|sediment)\b",
    ]),
    "daughter_cysts": ("Daughter cysts (honeycomb / rosette / multivesicular)", [
        r"\bdaughter (?:cysts?|vesicles?)\b", r"\bhoney[- ]?comb\b", r"\brosette\b", r"\bmulti[- ]?vesicular\b",
        r"\bspoke[- ]wheel\b", r"\bcysts? within (?:a |the )?cyst\b", r"\bmultiple internal cysts\b",
    ]),
    "septations": ("Internal septations", [
        r"\bmulti[- ]?septated\b", r"\bseptations?\b", r"\bseptated\b", r"\binternal septa\b",
        r"\bmultilocul(?:ar|ated)\b",
    ]),
    "detached_membrane": ("Detached laminated membrane / water-lily sign", [
        r"\bwater[- ]?lily(?: sign)?\b", r"\bdetached (?:laminated )?(?:membranes?|endocyst)\b", r"\bfloating membranes?\b",
        r"\bmembranes? (?:is |are )?(?:detached|floating|separated)\b", r"\bundulating membranes?\b",
        r"\b(?:big )?snake sign\b", r"\bserpent sign\b", r"\bcamalote sign\b", r"\bmembrane detachment\b",
        r"\bserpentine sign\b",
        r"\bfloating (?:T2[- ])?(?:hypointense |hyperdense |hyperattenuating )?(?:linear |curvilinear )?(?:structures?|bands?)\b",
        r"\b(?:undulating|wavy) (?:T2[- ])?(?:hypointense |hyperdense |hyperattenuating )?(?:linear |curvilinear )?(?:structures?|bands?)\b",
    ]),
    "solid_matrix": ("Daughter vesicles in solid / echogenic matrix", [
        r"\bsolid (?:echogenic )?matrix\b", r"\bechogenic matrix\b", r"\bmixed echogenic\b", r"\bcomplex (?:mixed )?(?:cyst|mass|lesion)\b",
        r"\bpredominantly solid\b.*\bdaughter\b", r"\bdaughter (?:cysts?|vesicles?) (?:embedded )?(?:in|within) (?:a )?(?:solid|echogenic)\b",
        r"\b(?:T2[- ])?(?:hypointense|intermediate[- ]signal) (?:solid )?matrix\b",
        r"\b(?:hyperdense|hyperattenuating|high[- ]attenuation|higher[- ]attenuation|soft[- ]tissue[- ]density) matrix\b",
    ]),
    "ball_of_wool": ("Heterogeneous degenerative content / ball-of-wool", [
        r"\bball[- ]of[- ]wool\b", r"\bball of yarn\b", r"\bwool\b", r"\bheterogene(?:ous|ously) (?:hypo|hyper)?echoic (?:degenerative )?content\b",
        r"\bdegenerat(?:ive|ed|ing) content\b", r"\bpseudo[- ]?(?:tumou?r|solid)\b", r"\bsolid[- ]appearing\b", r"\bcanyon\b",
        r"\bwhorled\b", r"\bheterogene(?:ous|ously) (?:predominantly )?(?:T2[- ])?hypointense\b",
        r"\bheterogene(?:ous|ously) (?:mixed[- ])?(?:attenuation|density)\b", r"\bfolded (?:membranes?|layers?)\b",
    ]),
    "calcification": ("Calcified wall / content", [
        r"\bcalcifi(?:ed|cation|cations)\b", r"\begg[- ]?shell\b", r"\bdense(?:ly)? calcific\b", r"\bposterior acoustic shadow(?:ing)?\b",
        r"\bcalcific (?:rim|wall|foci)\b",
        r"\bsignal void\b",
    ]),
    "complicated": ("Complication (rupture / infection / biliary communication)", [
        r"\bruptur(?:e|ed)\b", r"\binfect(?:ion|ed|ious)\b", r"\babscess\b", r"\b(?:cysto)?biliary communication\b", r"\bcommunicat(?:es|ion) with (?:the )?(?:bile|biliary)\b",
        r"\bair[- ]fluid level\b", r"\bfistula\b",
    ]),
    "serology_positive": ("Positive echinococcus serology", [
        r"\b(?:serology|elisa|iha|igg|western blot)[^.]{0,30}\b(?:positive|reactive)\b", r"\bpositive (?:hydatid |echinococc\w* )?(?:serology|elisa|iha)\b",
    ]),
}

# Negation cues (checked in a short window before the match, and right after)
NEG_BEFORE = [
    r"\bno\b", r"\bnot\b", r"\bwithout\b", r"\bnegative for\b", r"\babsence of\b", r"\bfree of\b", r"\bnor\b",
    r"\bno evidence of\b", r"\bruled out\b", r"\bno obvious\b", r"\bno definite\b", r"\bdenies\b",
]
NEG_AFTER = [r"^\s*(?:is|are|was|were)?\s*(?:not seen|not identified|not visualized|not visualised|absent|not present|not noted)\b"]

# Hedge cues -> weaker evidence
HEDGE = [r"\bpossible\b", r"\bpossibly\b", r"\bquestionable\b", r"\bsuspicious for\b", r"\b\?\b", r"\bequivocal\b", r"\bmay represent\b", r"\bsuggestive of\b"]

LOCATIONS = {
    "liver": [r"\bliver\b", r"\bhepatic\b", r"\b(?:right|left) lobe\b", r"\bsegment\s*[ivx0-9]+\b"],
    "lung": [r"\blungs?\b", r"\bpulmonary\b"],
    "spleen": [r"\bspleen\b", r"\bsplenic\b"],
    "kidney": [r"\bkidneys?\b", r"\brenal\b"],
    "peritoneum": [r"\bperitone(?:um|al)\b"],
}
