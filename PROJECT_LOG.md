# EchinoAI — Project Log
**DATANYX'26 · MJCET Hyderabad · PS 1502 "Decoding Hydatid Cyst Stages for the Right Treatment" (MedTech)**
_Last updated: Sat 28 Nov 2026, 17:15 IST · Judging: Sun 29 Nov, 09:30 IST_

| | |
|---|---|
| **Live app** | https://echinoai-98yuy9wtvyfau2n2vhqyas.streamlit.app |
| **Repo** | https://github.com/Ray-5106/EchinoAI (`main` = live app; `scan-type` = same as main) |
| **Android** | APK built by GitHub Actions (`.github/workflows/android-apk.yml`), opens the live app |
| **Team** | Monish S (lead: WHO rules, clinical logic, pitch) · Rayhan Hameed (app, ML, integration) · Lokesh R (CT image AI) · Darius A (slides) |
| **One line** | EchinoAI reads a hydatid cyst report, shows the evidence for its WHO stage, admits when it isn't sure, and leaves the final call to the doctor. |

---

## 1. Timeline (IST)

| Time | What happened |
|---|---|
| 11:25 | **Build plan locked** (PLAN.md): text-report-first staging, WHO rule engine + ML, conformal uncertainty, Streamlit, offline, doctor sign-off |
| 11:40 | **Research gap analysis** done: ~15 AI papers, 2 code repos, 1 public dataset; nobody reads written reports, shows sign-level evidence, admits uncertainty or links stage to treatment |
| 11:50 | **Methodology v2**: adopt what worked in papers (ResNet/EfficientNet features + SVM, hierarchy, Grad-CAM, 5-fold CV), add what nobody does |
| 12:00 | **Hopfield case memory** added to the plan (similar cases, memory vote, novelty flag) |
| 12:22 | **EchinoAI v1.1** pushed: extractor, rules, ML, Hopfield, conformal, treatment, Streamlit app |
| 12:25 | Renamed **EchoStage → EchinoAI** (Python package is still `echostage/`) |
| 12:37–12:46 | README redesigned in plain words, light/dark screenshots, Hopfield explained |
| 13:02–13:04 | **Android app** + GitHub Actions APK build |
| 13:12 | New app look: glass header, cream / deep green / mustard, big stage headline, phone-friendly |
| 13:26 | **Trust and accessibility pass**: scope banner, one-tap examples, "tested honestly" numbers, About/Data/Limits/Privacy/Team tabs, icon+word status, WCAG contrast, focus outlines, 44 px targets, reduced motion |
| 13:28–13:41 | Team tab names, baseline evaluation results committed |
| 13:45 | **Pitch script** updated (PITCH.md) with v1.1 numbers, web app + APK, 4-person roles |
| 14:30–16:30 | Idea pitch slot (planned: Monish speaks, Rayhan demos H04 → H09 → H13) |
| 16:43 | **Streamlit Cloud deployment confirmed working** |
| 16:50 | **Round 2 merge prepared** (40 hard cases, two-cyst rule, Gharbi→WHO, negative serology, PDF report, batch CSV, CPU image_model.py + Grad-CAM). Lives as a patch on a laptop. **Not yet on GitHub** |
| 16:53 | **Scan type selector (Ultrasound / CT / MRI)** pushed to main |
| 16:59 | **Ever-learning scan memory** pushed to main |
| 17:00 | Dataset search done (DATASETS.md): only CT has a real public dataset |
| 17:05 | NEXT_STEPS.md updated: Round 2 must go to its own `round2` branch |
| 17:10 | Step-by-step Word task briefs for Monish, Rayhan, Lokesh (to paste into ChatGPT) |
| 17:15 | This log |
| 18:10 | **Continuous learning for the report model** (`continual.py`): instant memory, gated retrain every 10 sign-offs, learned fusion weights, quarantine, rollback, honest prequential curve. New-hospital CT test: 65% → 80% right; 60% → 92% right when Confident |
| 18:10 | **Stage 2 · VEYRA link** (`monitor.py`, `hardware/`): stage → monitoring profile → MQTT → Round 1 wearable; learned patient baseline, anaphylaxis pattern, partial NEWS2, SMS; demo playback + live mode; ESP32-S3 firmware template |

---

## 2. Decisions (and why)

| # | Decision | Why |
|---|---|---|
| D1 | **Written report + structured fields first; images are an add-on** | The problem statement gives "a general description of the lesion"; reports work on a laptop with no GPU; every published system is image-only, so this is our main differentiator |
| D2 | **Three independent opinions: WHO rule engine + ML text model + Hopfield case memory**, fused 0.40 / 0.40 / 0.20 | Rules are transparent; ML catches wording patterns; memory gives case-based evidence. When they disagree, that is an uncertainty signal |
| D3 | **Evidence = exact words for every WHO sign**, with negation ("no daughter cysts") and hedging ("possibly") | Directly answers "highlight the data supporting each assessment" |
| D4 | **Conformal prediction set (90% coverage) + three statuses**: Confident / Needs expert review / Insufficient data | Directly answers "indicate uncertainty"; being unsure is allowed, being confidently wrong is not |
| D5 | **Offline, CPU-only, no LLM in the decision** | District hospitals; deterministic and auditable |
| D6 | **Treatment shown as guideline options for clinician review, with warnings**; doctor accepts or overrides with a reason; audit log | Safety; "subject to medical expert validation" |
| D7 | **Streamlit web app + Android APK** | Fastest polished demo; judges can open it on a phone |
| D8 | **Synthetic training data, said openly** | No organiser dataset of written reports; generated from WHO-IWGE criteria with noise, plus hand-written hard cases |
| D9 | **Honest image evaluation**: report image-level AND patient-safe split | Consecutive Kaggle file numbers are slices of the same patient; random splits leak and inflate papers' 92–94% |
| D10 | **Assumed mapping of Kaggle CT folders: Gharbi I–V → CE1, CE3a, CE2, CE4, CE5** | Dataset authors only cite Gharbi; folder 5 shows calcified cysts (fits CE5). Always called "assumed" |
| D11 | **Two cysts in one report → stage by the most active cyst and flag review** | The most active cyst drives treatment |
| D12 | **Scan type selector; each scan type has its own image model; the CT model is never run on US/MRI** | The images look completely different, so a cross-modality answer would be meaningless |
| D13 | **No public US/MRI datasets → stage US/MRI from the report, and say so** | Only CT has a real public set (2,416 images); US (85) and MRI (42) sets are supplementary-only and tiny |
| D14 | **Ever-learning memory learns ONLY from clinician-confirmed scans, never its own predictions** | A model that learns from its own guesses reinforces its own mistakes |
| D15 | **Memory stores only re-encoded pixels + confirmed stage + random case ID** | Strips file name, EXIF/DICOM tags and report text. Text burned into the image can't be removed automatically, so doctors are asked to crop it |
| D16 | **Self-retraining every 5 confirmed scans, with a quality gate, versions and rollback** | A new version goes live only if not worse (cross-validated); the old model's score on new scans is logged before learning them |
| D17 | **Round 2 goes to its own `round2` branch, then Claude merges** | Main moved at 17:00; copying Round 2 files over main would silently delete the new features |
| D18 | **Branch per person** (`monish`, `round2`, `lokesh`); only Rayhan / Claude merge to main | Avoid conflicts and broken live demos |
| D19 | **Report model learns continuously, gated against the BASE model** (not the previous version) | Comparing only to the last version let small allowed losses add up (96.9% → 96.0% when Confident); anchoring to the base stops the slide |
| D20 | **Stage 2 = Round 1 VEYRA wearable, driven by EchinoAI's stage** | Organisers allow Round 1 parts; staging decides who is at risk (rupture, lung, post-PAIR anaphylaxis, albendazole at home) |
| D21 | **Wearable learns each patient's normal, only from normal readings, refusing slow drift** | A fever must not become the new normal; same rule as "never learn from your own guesses" |
| D22 | **MQTT with random patient codes**; public broker for the cloud demo, Mosquitto on the Pi for offline | No names on a public broker |

---

## 3. What is built (state at 17:15)

### Live on main
| Part | File(s) | Status |
|---|---|---|
| WHO sign extractor (evidence spans, negation, hedging) | `echostage/lexicon.py`, `extract.py` | ✅ ultrasound wording; CT/MRI wording **to do (Monish)** |
| WHO rule engine (stage, phase, fired rules, missing signs) | `echostage/rules.py` | ✅ (two-cyst + Gharbi + serology rules are in Round 2) |
| ML text model (TF-IDF + signs, logistic regression, temperature scaling) | `echostage/model.py` | ✅ |
| Hopfield case memory (reports) | `echostage/hopfield.py` | ✅ similar cases, memory vote, novelty |
| Conformal prediction set + calibration | `echostage/conformal.py` | ✅ |
| Fusion + statuses + reasons | `echostage/pipeline.py` | ✅ |
| Treatment options + warnings | `echostage/treatment.py` | ✅ (wording check vs WHO-IWGE 2010 / WHO 2025 **to do**) |
| Streamlit app: evidence highlights, 3 opinions, sign-off, audit log, tabs | `app.py` | ✅ |
| **Scan type: Ultrasound / CT / MRI** + image upload per type | `echostage/imaging.py`, `app.py` | ✅ new |
| **Ever-learning scan memory** (de-identified, versioned, rollback) | `echostage/learning.py`, `app.py` | ✅ new |
| Android APK | `android/`, GitHub Actions | ✅ |
| Evaluation | `eval.py` → `logs/eval_results.json` | ✅ |

### Ready but NOT on GitHub yet (Round 2 patch)
40 hard cases (H26–H40) · two-cyst rule · Gharbi I–V → WHO · negative serology · **PDF report** · **batch CSV mode** · CPU-ready `image_model.py --data` · CT image section with **Grad-CAM** + image-vs-report agreement.

### Tested (17:00)
- 3 scan types × (report + image, image only): all pass
- Full teach-and-retrain loop in the app: stored, de-identified (no trace of the file name "Ravi_Kumar_MRN123"), retrained v1 at 6 scans, self-trained prediction shown
- Duplicate scans blocked; no clinician name → refused; rollback works
- `eval.py` runs

---

## 4. Numbers

| Metric | v1.1 on main (25 hard cases) | Round 2 (40 hard cases) |
|---|---|---|
| Correct when **Confident** (synthetic test, n=560) | 96.9% | **97.0%** |
| Correct when **Confident** (hard cases) | 100% | **100%** |
| Top-1 accuracy (synthetic / hard) | 87.7% / 84% | 88.6% / 82.5% |
| Macro-F1 (synthetic / hard) | 0.87 | 0.88 / 0.84 |
| 90% set coverage (synthetic / hard) | 92.7% / 96% | 94.1% / 97.5% |
| Confident rate (synthetic / hard) | 70.2% / 64% | 71.8% / 57.5% |
| CT image model (image-level vs patient-safe) | — | **pending (Lokesh)** |

Every hard-case error is flagged as review or insufficient data, never wrongly confident. All test data is synthetic or hand-written: **not validated on real patients**.

---

## 5. Key findings

**The problem is real**
- India: 1–200 human CE cases per 100,000 per year (problem statement)
- 47.6% of cysts treated inappropriately vs WHO-IWGE (Italian study, PMC4824237)
- Expert agreement on WHO staging only κ ≈ 0.60–0.64 (AJTMH 2017)
- 71.2% of CE publications gave no cyst classification (cited in AJTMH 2024)

**The gap (RESEARCH_GAP_ANALYSIS.md)**: ~15 AI papers, 2 code repos, 0 tools that read a written report, show which WHO sign was used, admit uncertainty, or link stage to treatment. CE3 (transitional) is the weak spot of every image model.

**Data (DATASETS.md)**
| Scan | Public data | Our approach |
|---|---|---|
| CT | Kaggle `tahamu/hydatid-cyst`: 2,416 images, 119 patients, 5 classes | Image model + Grad-CAM, patient-safe split |
| Ultrasound | 85 images (Bioengineering 2025, supplementary only) | Report-based staging + learns from confirmed scans |
| MRI | 42 images from 9 papers (same paper, supplementary only) | Report-based staging + learns from confirmed scans |

**Clinical notes on scan types**: WHO-IWGE stages are defined on ultrasound. CT shows fine detail (wall, membranes, hydatid sand) less clearly but is better for calcification and cysts outside the liver. MRI (T2) shows membranes and daughter cysts best but shows calcification poorly.

---

## 6. Open issues and risks

| Issue | Risk | Owner / action |
|---|---|---|
| **Round 2 not on GitHub** | Live app lacks PDF, batch, 40 cases, Grad-CAM; copying files over main would wipe new features | Rayhan: push to `round2` branch → Claude merges |
| Live app has **no torch / CT model** | CT image section says "model not installed" online | Use the demo laptop for the CT image demo; online shows report staging + memory |
| **Case memory resets** when Streamlit Cloud restarts | Demo shows empty memory | Rayhan: confirm 6+ scans shortly before judging |
| Report reader knows only **ultrasound words** | CT/MRI reports may come back "insufficient" | Monish: CT/MRI synonyms + 3–5 test cases |
| Free hosting **sleeps** when idle (30–60 s wake-up) | Slow first load in front of judges | Open the app 15 min before; load H04 once |
| **Team name differs**: PITCH.md says "Tech Forge, Chennai Institute of Technology", app says "Team XLGAH" | Inconsistent branding on stage | Monish/Darius: pick one, fix deck + app Team tab |
| Hard cases H17, H23, H36 not confidently correct | Lower top-1 on hard cases | Monish (fix only if 100%-when-Confident holds) |
| Treatment wording not yet checked against the papers | Clinical accuracy questions from judges | Monish: WHO-IWGE 2010 + WHO 2025 |
| Pitch numbers are v1.1 | Mismatch with Round 2 results | Darius: update after merge |

---

## 7. What's next

| Time | Monish | Rayhan | Lokesh | Darius |
|---|---|---|---|---|
| **Now** | Branch `monish`; check H17/H23/H36 | **Push Round 2 to `round2`** | Wait for Round 2, install torch | Deck: scan type + ever-learning slides |
| until 20:00 | CT/MRI lexicon + cases; treatment check | Check live app (phone + APK); demo laptop setup | Train CT model, send image-level vs patient-safe table | Results + image slides |
| **20:00** | Push `monish` | Merge `monish` | Model files → Rayhan | Deck v2 |
| 21:00–00:00 | H41–H55 (CL, CE1 vs CL) | Optional: HistGradientBoosting | Optional: Colab fine-tune (group split); check US/MRI supplementary data | Demo script |
| 23:30 | Push `monish` | Merge `monish` | — | — |
| 01:00–03:00 | Mentor session: write feedback below | ← | ← | ← |
| **03:00** | MVP freeze: tag `mvp-0300` | | | |
| 03:00–08:00 | Fix only mentor points; rehearse pitch ×2 | Confirm 6+ scans in memory; backup video | — | Final deck |
| **08:00** | Code freeze: tag `final` | | | |
| **09:30** | **Judging** | | | |

**Demo order:** H04 (confident CE3b) → H09 (insufficient) → H13 (ruptured → surgery) → H30 (two cysts) → Download PDF → choose CT, upload a CT image → sign off with "teach the memory" → similar-case thumbnails + Ever-learning tab.

---

## 8. Mentor feedback (01:00–03:00)
_Write each point here: who said it, what, and what we changed._

-

---

## 9. Where things are
| Doc | What's in it |
|---|---|
| PLAN.md | Locked build plan, architecture, methodology, scope tiers |
| RESEARCH_GAP_ANALYSIS.md | 15 existing systems, their gaps, problem evidence, sources |
| PITCH.md | One-liner, 30 s / 60 s / 3 min pitch, judge Q&A, don'ts |
| TEAM_TASKS.md | Original per-person tasks (morning) |
| NEXT_STEPS.md | Round 2 summary + current per-person tasks |
| DATASETS.md | Image datasets by scan type |
| EchinoAI_{Monish,Rayhan,Lokesh}_tasks.docx | Step-by-step briefs to paste into ChatGPT |
| PROJECT_LOG.md | This file |
