"""Stage + size + complications -> guideline management options. Owner: Monish.

Source: WHO-IWGE Expert Consensus 2010 (Brunetti et al., Acta Tropica 114:1-16) stage-specific
approach for UNCOMPLICATED hepatic CE, plus WHO 2025 treatment guidelines note on complicated cysts.
VERIFY wording against the paper before the demo. These are OPTIONS FOR CLINICIAN REVIEW, not orders.
"""


def management_options(stage, size_cm=None, is_complicated=False, location=None, candidates=None):
    opts, warnings, notes = [], [], []

    if is_complicated:
        opts.append("Surgery is usually the treatment of choice for complicated cysts (rupture, infection, "
                    "biliary communication) - refer to a surgical centre")
        warnings.append("PAIR is contraindicated when there is biliary communication or rupture")
        return _pack(opts, warnings, notes, stage, size_cm, location)

    if location and location not in ("liver",):
        notes.append(f"Cyst location: {location}. The stage-specific algorithm below is defined for LIVER cysts; "
                     "lung/other-organ cysts usually need specialist (often surgical) management.")
        if location == "lung":
            warnings.append("PAIR is not used for lung cysts")

    if stage is None:
        opts.append("Insufficient data to stage - repeat ultrasound by an experienced operator, consider serology / CT / MRI")
    elif stage == "CL":
        opts.append("Undetermined cystic lesion: serology + follow-up ultrasound (or MRI) to look for CE signs before any treatment")
    elif stage in ("CE1", "CE3a"):
        if size_cm is None:
            opts.append("Size needed to choose: <5 cm albendazole alone; 5-10 cm PAIR + albendazole; >10 cm catheterisation or surgery")
            notes.append("Cyst size not found in the data - please measure the largest diameter")
        elif size_cm < 5:
            opts.append(f"{size_cm:.1f} cm (<5 cm): albendazole alone")
        elif size_cm <= 10:
            opts.append(f"{size_cm:.1f} cm (5-10 cm): PAIR + albendazole cover")
        else:
            opts.append(f"{size_cm:.1f} cm (>10 cm): percutaneous catheterisation or surgery, with albendazole cover")
    elif stage in ("CE2", "CE3b"):
        opts.append("Albendazole, non-PAIR percutaneous techniques (e.g. modified catheterisation), or surgery")
        warnings.append("PAIR is NOT advised for CE2/CE3b: daughter cysts make it prone to relapse")
        if stage == "CE3b":
            warnings.append("CE3b: evidence for the best treatment is weakest - CE3b responds least to non-surgical "
                            "treatment; uncomplicated, asymptomatic CE3b may be watched - expert review recommended")
    elif stage in ("CE4", "CE5"):
        opts.append("Uncomplicated inactive cyst: watch-and-wait with periodic imaging follow-up (no drug/procedure needed)")
        notes.append("Inactive cysts can occasionally reactivate - keep follow-up imaging")

    if candidates and len(candidates) > 1 and stage is not None:
        alt_phases = {c for c in candidates}
        if any(c in ("CE1", "CE2", "CE3a", "CE3b") for c in alt_phases) and any(c in ("CE4", "CE5") for c in alt_phases):
            warnings.append("Possible stages span ACTIVE and INACTIVE phases - treatment choice changes; confirm stage first")
    return _pack(opts, warnings, notes, stage, size_cm, location)


def _pack(opts, warnings, notes, stage, size_cm, location):
    return {"options": opts, "warnings": warnings, "notes": notes,
            "disclaimer": "Decision support only. Final management must be decided by the treating clinician "
                          "(WHO-IWGE 2010 expert consensus; WHO 2025 CE treatment guidelines)."}
