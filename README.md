<p align="center">
  <img src="assets/hero.svg" alt="EchinoAI: evidence-first WHO-IWGE hydatid cyst staging" width="100%">
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-0b1124?style=for-the-badge&logo=python&logoColor=white&labelColor=1d2a50">
  <img alt="Streamlit" src="https://img.shields.io/badge/Streamlit-app-0b1124?style=for-the-badge&logo=streamlit&logoColor=white&labelColor=1d2a50">
  <img alt="scikit-learn" src="https://img.shields.io/badge/scikit--learn-ML-0b1124?style=for-the-badge&logo=scikitlearn&logoColor=white&labelColor=1d2a50">
  <img alt="Offline" src="https://img.shields.io/badge/runs-offline%20%C2%B7%20CPU%20only-0b1124?style=for-the-badge&labelColor=1d2a50">
  <img alt="DATANYX'26" src="https://img.shields.io/badge/DATANYX'26-PS%201502-0b1124?style=for-the-badge&labelColor=7c3aed">
</p>

<p align="center"><b>Other tools give a black-box label. EchinoAI shows its evidence, says when it isn't sure, and leaves the decision to the doctor.</b></p>

---

## What it does

EchinoAI reads an ultrasound or CT **report** (plus optional structured fields) and:

1. **Finds the WHO-IWGE signs** (daughter cysts, water-lily sign, calcified wall …) and highlights the **exact words** that support each one, including negations like *"no daughter cysts"*.
2. **Stages the cyst** as CL or CE1 to CE5, with CE3a and CE3b handled separately, and gives the phase (active / transitional / inactive).
3. **Says how sure it is**: a 90% conformal prediction set, a novelty flag, and a list of the signs that are missing from the report.
4. **Lists guideline management options** (albendazole, PAIR, surgery, watch-and-wait) with warnings, **for the clinician to accept or override**. Every decision goes to an audit log.

<p align="center">
  <img src="assets/stages.svg" alt="The seven WHO-IWGE stages" width="100%">
</p>

## How it decides

```mermaid
flowchart LR
    A[Report text<br/>+ structured fields] --> B[Sign extractor<br/>evidence spans + negation]
    B --> C[WHO rule engine<br/>transparent checklist]
    B --> D[ML text model<br/>TF-IDF + signs, calibrated]
    B --> E[Hopfield case memory<br/>similar cases + novelty]
    C --> F[Fusion]
    D --> F
    E --> F
    F --> G[Conformal set<br/>90% coverage]
    G --> H{Status}
    H -->|CONFIDENT| I[Management options]
    H -->|NEEDS EXPERT REVIEW| I
    H -->|INSUFFICIENT DATA| J[What's missing]
    I --> K[Doctor accept / override<br/>audit log]
    J --> K
```

| Engine | File | What it adds |
|---|---|---|
| WHO rule engine | `echostage/rules.py` | Fully transparent, records which rule fired and which signs are missing |
| ML text model | `echostage/model.py` | TF-IDF words + char n-grams + WHO sign vector, logistic regression, temperature-scaled |
| Hopfield case memory | `echostage/hopfield.py` | Modern continuous Hopfield network (Ramsauer et al. 2020): similar reference cases, a memory vote, a novelty flag |

When the engines disagree, the set has more than one stage, or the case looks unlike anything in memory, EchinoAI says so and asks for expert review.

<p align="center">
  <img src="assets/card.svg" alt="EchinoAI key results" width="100%">
</p>

## Results so far

| Metric | Synthetic test (n = 560) | Hand-written hard cases (n = 25) |
|---|---|---|
| Top-1 accuracy (fused) | 87.7% | 84% |
| Macro-F1 | 0.87 | 0.84 |
| Cases called CONFIDENT | 70.2% | 64% |
| **Accuracy when CONFIDENT** | **96.9%** | **100%** |
| Conformal coverage (target 90%) | 92.7% | 96% |
| Average prediction-set size | 1.33 | 1.48 |
| Rules only / ML only / memory only | 67.3% / 88.4% / 85.7% | 84% / 80% / – |

> **Honest note:** the text data is synthetic, generated from the WHO-IWGE criteria (there was no organiser dataset). The hard cases are hand-written to be messy. Numbers on real reports will differ.

## Quick start (Windows PowerShell)

```powershell
git clone https://github.com/Ray-5106/EchinoAI.git
cd EchinoAI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python eval.py          # trains + evaluates, writes logs/eval_results.json
streamlit run app.py    # opens http://localhost:8501
```

Pick a sample in the sidebar (try **H04**, **H09**, **H13**) and press **Analyse**.

## Repo map

| File | Owner | What |
|---|---|---|
| `echostage/lexicon.py` | A · Monish | WHO sign patterns, negation and hedge cues |
| `echostage/extract.py` | A · Monish | text + fields → signs with evidence spans |
| `echostage/rules.py` | A · Monish | WHO decision rules, candidates, missing signs |
| `echostage/treatment.py` | A · Monish | stage + size + complications → options + warnings |
| `tests/hard_cases.csv` | A · Monish | hand-written hard test cases |
| `image_model.py` | B | CT image module (ResNet-50 / EfficientNet-B0 + SVM, Grad-CAM), runs on Kaggle GPU |
| `app.py` | C | Streamlit UI, evidence highlights, sign-off, audit log |
| `echostage/pipeline.py` | C | train / analyse, fusion, status logic |
| `echostage/model.py` | C | text ML model |
| `echostage/conformal.py` | C | temperature scaling, conformal sets, ECE |
| `echostage/hopfield.py` | C | Hopfield case memory |
| `eval.py` | C | metrics |
| `echostage/synthetic.py` | Claude | synthetic report generator |
| `tools/make_readme_art.py` | C | regenerates the README cards in `assets/` |

## Team XLGAH

Built in 24 hours at **DATANYX'26**, MJCET Hyderabad, for problem statement **1502: Decoding Hydatid Cyst Stages for the Right Treatment**.

---

<p align="center"><sub><b>Decision support only, not a diagnostic device.</b> Every stage and treatment option is for review by a qualified clinician.</sub></p>
