"""Synthetic ultrasound / CT / MRI report generator built from WHO-IWGE criteria.

Clearly SYNTHETIC - tell the judges. Designed to be realistic and hard:
varied phrasing, negations, hedges, missing key signs ("general description"),
distractor text, Gharbi wording, multiple sizes/locations, and a little label noise.
"""
import random
import csv

STAGE_PHRASES = {
    "CL": {
        "core": ["a unilocular anechoic cyst", "a simple-appearing anechoic cystic lesion", "a thin-walled cyst with clear fluid",
                 "an anechoic fluid-filled lesion"],
        "support": [],
        "negate": ["no visible wall", "no internal septations", "no daughter cysts", "no calcification", "no hydatid sand"],
    },
    "CE1": {
        "core": ["a unilocular anechoic cyst", "an anechoic unilocular cyst", "a uniformly anechoic content cyst",
                 "a fluid-filled unilocular cyst"],
        "support": ["with a visible wall showing the double-line sign", "with a distinct echogenic wall",
                    "with hydatid sand that moves on repositioning (snowflake sign)", "with a double contour wall",
                    "with mobile echogenic foci consistent with hydatid sand"],
        "negate": ["no daughter cysts", "no septations", "no calcification", "no detached membrane"],
    },
    "CE2": {
        "core": ["a multivesicular cyst with multiple daughter cysts", "a honeycomb appearance with daughter cysts",
                 "a rosette pattern of daughter cysts", "multiple daughter cysts within the mother cyst",
                 "a multiseptated cyst with a honeycomb pattern"],
        "support": ["the septations represent walls of daughter cysts", "spoke-wheel arrangement of internal cysts"],
        "negate": ["no calcification", "no solid matrix", "no detached membrane"],
    },
    "CE3a": {
        "core": ["a detached laminated membrane floating in the cyst (water-lily sign)", "a water lily sign",
                 "an undulating floating membrane", "detached endocyst within the cyst", "membranes are detached from the wall"],
        "support": ["anechoic fluid around the floating membrane"],
        "negate": ["no daughter cysts", "no calcification", "no solid matrix"],
    },
    "CE3b": {
        "core": ["daughter cysts embedded within a solid echogenic matrix", "daughter vesicles within a solid matrix",
                 "a complex mixed echogenic cyst with daughter cysts", "a predominantly solid lesion with daughter vesicles in echogenic matrix"],
        "support": ["the matrix is heterogeneous", "few residual daughter vesicles at the periphery"],
        "negate": ["no calcification", "no rupture"],
    },
    "CE4": {
        "core": ["heterogeneous hypoechoic degenerative content giving a ball-of-wool appearance", "a ball of wool sign",
                 "heterogeneous degenerative content with no daughter cysts", "a solid-appearing pseudotumour lesion"],
        "support": ["canyon-like folded membranes", "mixed hypo and hyperechoic content"],
        "negate": ["no daughter cysts", "no detached membrane"],
    },
    "CE5": {
        "core": ["a densely calcified cyst wall", "eggshell calcification of the cyst wall", "a calcified lesion with posterior acoustic shadowing",
                 "a cyst with thick calcified rim"],
        "support": ["heterogeneous degenerative content within", "dense calcific foci"],
        "negate": ["no daughter cysts", "no anechoic component"],
    },
}

# CT and MRI wording for the same WHO-IWGE stages (WHO stages are defined on ultrasound; these are the usual
# cross-sectional descriptions: CT = attenuation / density, MRI = T2 signal; calcification is best seen on CT).
MOD_PHRASES = {
    "CT": {
        "CL": {"core": ["a well-defined hypodense cystic lesion of fluid attenuation", "a simple-appearing hypodense cyst",
                        "a homogeneous water-density cyst"],
               "support": [], "negate": ["no visible wall", "no internal septa", "no calcification", "no enhancement"]},
        "CE1": {"core": ["a unilocular hypodense cyst of fluid attenuation", "a unilocular cyst of water density"],
                "support": ["with a thin enhancing wall", "with a well-defined slightly hyperattenuating wall",
                            "with dependent hyperdense debris (hydatid sand)"],
                "negate": ["no daughter cysts", "no internal septa", "no calcification"]},
        "CE2": {"core": ["a multilocular cyst with multiple peripheral daughter cysts of lower attenuation",
                         "a cyst with multiple daughter cysts giving a rosette pattern", "a multivesicular cyst with daughter cysts"],
                "support": ["daughter cysts are hypodense relative to the mother cyst fluid"],
                "negate": ["no calcification", "no solid matrix"]},
        "CE3a": {"core": ["floating curvilinear hyperdense structures within the cyst (detached membranes)",
                          "a water lily sign with floating membranes", "detached endocyst with a serpentine sign"],
                 "support": ["fluid attenuation around the floating membranes"],
                 "negate": ["no daughter cysts", "no calcification"]},
        "CE3b": {"core": ["daughter cysts embedded in a hyperattenuating matrix", "hypodense daughter vesicles within a solid matrix",
                          "a complex cyst with daughter cysts in a soft-tissue-density matrix"],
                 "support": ["the matrix is heterogeneous"], "negate": ["no rupture"]},
        "CE4": {"core": ["a heterogeneous mixed-attenuation solid-appearing lesion with folded membranes",
                         "a pseudotumoural heterogeneous density lesion"],
                "support": ["whorled internal pattern"], "negate": ["no daughter cysts", "no enhancement"]},
        "CE5": {"core": ["a lesion with thick calcified wall", "dense eggshell calcification of the cyst wall",
                         "a completely calcified cyst"],
                "support": ["heterogeneous content within"], "negate": ["no daughter cysts", "no fluid component"]},
    },
    "MRI": {
        "CL": {"core": ["a simple-appearing T1 hypointense, T2 hyperintense cyst", "a homogeneously T2 hyperintense unilocular cyst"],
               "support": [], "negate": ["no hypointense rim", "no internal septa", "no daughter cysts"]},
        "CE1": {"core": ["a unilocular cyst with homogeneous T2 hyperintense fluid", "a T1 hypointense, T2 hyperintense unilocular cyst"],
                "support": ["with a continuous T2 hypointense rim (rim sign)", "with a low-signal wall",
                            "with dependent debris (hydatid sand)"],
                "negate": ["no daughter cysts", "no internal septa", "no detached membrane"]},
        "CE2": {"core": ["a multilocular cyst with multiple T2 hyperintense daughter cysts",
                         "daughter cysts arranged in a rosette within the mother cyst", "a multivesicular cyst"],
                "support": ["daughter cysts slightly hypointense to the mother cyst fluid on T1", "T2 hypointense rim"],
                "negate": ["no solid matrix", "no detached membrane"]},
        "CE3a": {"core": ["floating undulating T2 hypointense linear structures within the cyst", "detached membranes with a serpentine sign",
                          "a water lily sign on T2-weighted images"],
                 "support": ["T2 hyperintense fluid around the membranes"], "negate": ["no daughter cysts"]},
        "CE3b": {"core": ["T2 hyperintense daughter vesicles embedded in a T2 hypointense solid matrix",
                          "daughter cysts within an intermediate-signal matrix"],
                 "support": ["heterogeneous matrix"], "negate": ["no rupture"]},
        "CE4": {"core": ["a heterogeneous predominantly T2 hypointense lesion with a whorled pattern",
                         "folded membranes giving a ball of wool appearance on T2"],
                "support": ["low signal on T1 and T2"], "negate": ["no daughter cysts", "no fluid component"]},
        "CE5": {"core": ["a lesion with signal void of the wall consistent with calcification", "a calcified cyst wall with signal void"],
                "support": ["low signal on all sequences"], "negate": ["no daughter cysts"]},
    },
}
MOD_OPENERS = {"CT": ["CECT abdomen shows", "CT abdomen reveals", "Contrast-enhanced CT demonstrates", "NCCT abdomen: there is"],
               "MRI": ["MRI abdomen shows", "MR imaging reveals", "MRI liver demonstrates", "On T2-weighted MRI there is"]}
MOD_GENERIC = {"CT": ["a hypodense lesion", "a complex cystic lesion", "a low-attenuation lesion"],
               "MRI": ["a T2 hyperintense lesion", "a complex cystic lesion", "a cystic lesion"]}

GHARBI = {"CE1": "Gharbi type I", "CE2": "Gharbi type III", "CE3a": "Gharbi type II", "CE4": "Gharbi type IV", "CE5": "Gharbi type V"}
LOCS = ["right lobe of the liver", "left lobe of the liver", "segment VI of the liver", "segment VII of the liver",
        "liver segment IVa", "right hepatic lobe", "spleen", "right lung lower lobe"]
OPENERS = ["Ultrasound abdomen shows", "USG abdomen reveals", "Sonography demonstrates", "Real-time ultrasound of the abdomen shows",
           "On ultrasound there is", "Findings:"]
DISTRACT = ["Gall bladder is normal.", "Both kidneys normal in size and echotexture.", "No free fluid.", "Spleen normal.",
            "Portal vein normal calibre.", "Mild fatty liver.", "No intrahepatic biliary dilatation.", "Pancreas obscured by bowel gas."]
HEDGES = ["possibly ", "likely ", "suggestive of ", ""]


def _size(rng):
    a = round(rng.choice([rng.uniform(2, 5), rng.uniform(5, 10), rng.uniform(10, 16)]), 1)
    b = round(a * rng.uniform(0.6, 0.95), 1)
    return a, (f"{a} x {b} cm" if rng.random() < 0.7 else f"{int(a*10)} mm")


def make_report(stage, rng, difficulty=0.3, modality="US"):
    ph = STAGE_PHRASES[stage] if modality == "US" else MOD_PHRASES[modality][stage]
    openers = OPENERS if modality == "US" else MOD_OPENERS[modality]
    size, size_txt = _size(rng)
    loc = rng.choice(LOCS)
    parts = [f"{rng.choice(openers)} {rng.choice(ph['core'])} measuring {size_txt} in the {loc}."]
    if ph["support"] and rng.random() < 0.6:
        parts.append(rng.choice(ph["support"]).capitalize() + ".")
    if rng.random() < 0.6:
        negs = rng.sample(ph["negate"], k=min(len(ph["negate"]), rng.randint(1, 2)))
        parts.append(" ".join(n.capitalize() + "." for n in negs))
    if stage in GHARBI and rng.random() < 0.15:
        parts.append(f"Appearance corresponds to {GHARBI[stage]}.")
    if rng.random() < 0.15:
        parts.append(rng.choice(["Hydatid serology (ELISA) positive.", "Serology negative.", "IHA reactive."]))
    if rng.random() < 0.05 and stage not in ("CE4", "CE5"):
        parts.append(rng.choice(["Cyst appears ruptured with communication with the bile duct.", "Features suggest an infected cyst."]))
    for _ in range(rng.randint(0, 3)):
        parts.append(rng.choice(DISTRACT))
    text = " ".join(parts)

    # difficulty: degrade to a "general description" (drop the pathognomonic phrase)
    if rng.random() < difficulty:
        generic = rng.choice(["a cystic lesion", "a complex cystic lesion", "a cyst with internal echoes", "a hepatic cyst"]
                             if modality == "US" else MOD_GENERIC[modality])
        text = f"{rng.choice(openers)} {generic} measuring {size_txt} in the {loc}. " + " ".join(parts[1:])
    if rng.random() < 0.1:
        text = text.replace(rng.choice(ph["core"]), rng.choice(HEDGES) + rng.choice(ph["core"]))
    return text, size, loc


def generate(n_per_stage=300, seed=42, difficulty=0.3, label_noise=0.02, modalities=None):
    """modalities: None = ultrasound only (reproduces the original data exactly), or e.g.
    {"US": 0.6, "CT": 0.2, "MRI": 0.2} to mix in CT and MRI wording."""
    rng = random.Random(seed)
    stages = list(STAGE_PHRASES)
    rows = []
    for st in stages:
        for i in range(n_per_stage):
            modality = "US"
            if modalities:
                r, acc = rng.random(), 0.0
                for m, pm in modalities.items():
                    acc += pm
                    if r < acc:
                        modality = m
                        break
            text, size, loc = make_report(st, rng, difficulty, modality)
            label = st
            if rng.random() < label_noise:
                label = rng.choice(stages)
            row = {"case_id": f"SYN-{st}-{i:04d}", "patient_id": f"P{rng.randint(0, 10**6):06d}",
                   "report": text, "size_cm": size, "stage": label}
            if modalities:
                row["modality"] = modality
            rows.append(row)
    rng.shuffle(rows)
    return rows


def save_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    import os
    os.makedirs("data/synthetic", exist_ok=True)
    save_csv(generate(300, seed=42), "data/synthetic/train.csv")                    # ultrasound only (unchanged)
    save_csv(generate(80, seed=7), "data/synthetic/test.csv")
    # CT + MRI test reports: the model is NOT trained on these; CT/MRI wording is handled by the sign lexicon
    save_csv(generate(40, seed=11, modalities={"CT": 0.5, "MRI": 0.5}), "data/synthetic/test_ct_mri.csv")
    print("wrote data/synthetic/train.csv, test.csv, test_ct_mri.csv")


# ---------------- "a new hospital": CT-style reports with local shorthand ----------------
# Used ONLY to demonstrate continuous learning honestly: the rule lexicon was written for ultrasound wording,
# so these reports are a real distribution shift. Never mixed into the fixed test sets.
CT_PHRASES = {
    "CL": ["a well-defined hypodense lesion of fluid attenuation with an imperceptible wall",
           "a simple-looking hypodense cystic lesion, fluid density, wall not seen",
           "a non-enhancing fluid-density lesion, no wall made out"],
    "CE1": ["a unilocular fluid-attenuation cyst with a thin slightly hyperdense enhancing wall",
            "a uniloc cyst, wall +, dependent hyperdense debris (sand) +",
            "a fluid-density cyst with a well-defined hyperdense rim and layering debris"],
    "CE2": ["a multiloculated cyst with peripheral lower-attenuation locules in a cartwheel arrangement",
            "multiple DCs arranged peripherally (wheel-spoke pattern) within the mother cyst",
            "a mother cyst packed with hypodense locules, cartwheel appearance"],
    "CE3a": ["linear hyperdense floating membranes within the cyst (serpent sign)",
             "detached undulating endocyst, whirl sign +",
             "WLS + with collapsed membranes floating in fluid"],
    "CE3b": ["hypodense locules (DCs) embedded in a mixed-attenuation solid matrix",
             "a mixed-density lesion with peripheral locules inside a soft-tissue density matrix",
             "solid-appearing matrix containing residual DCs"],
    "CE4": ["a heterogeneous mixed-attenuation pseudotumoral mass with folded internal membranes, no locules",
            "a solid-appearing heterogeneous lesion, no DCs, convoluted internal linear densities",
            "an involuted heterogeneous mass, no fluid locules seen"],
    "CE5": ["a lesion with thick peripheral rim calc. (HU > 200)",
            "dense eggshell rim calcification with heterogeneous content",
            "a completely calcified lesion, rim calc. +"],
}
CT_OPENERS = ["CECT abdomen:", "CT abdomen (P+C):", "NCCT/CECT shows", "Contrast CT reveals", "CT impression:"]
CT_DISTRACT = ["No ascites.", "Bowel loops unremarkable.", "No lymphadenopathy.", "Kidneys enhance normally.",
               "Lung bases clear.", "IVC and portal vein patent."]


def make_ct_report(stage, rng, generic=0.2):
    size, size_txt = _size(rng)
    loc = rng.choice(LOCS)
    core = rng.choice(CT_PHRASES[stage])
    if rng.random() < generic:
        core = rng.choice(["a cystic lesion", "a complex lesion", "a mixed-density cystic lesion"])
    parts = [f"{rng.choice(CT_OPENERS)} {core} measuring {size_txt} in the {loc}."]
    for _ in range(rng.randint(0, 2)):
        parts.append(rng.choice(CT_DISTRACT))
    return " ".join(parts), size


def generate_new_hospital(n=120, seed=2026):
    """A stream of CT-style reports from a 'new hospital', in arrival order (stages mixed)."""
    rng = random.Random(seed)
    stages = list(CT_PHRASES)
    rows = []
    for i in range(n):
        st = rng.choice(stages)
        text, size = make_ct_report(st, rng)
        rows.append({"case_id": f"NH-{i:04d}", "report": text, "size_cm": size, "stage": st})
    return rows
