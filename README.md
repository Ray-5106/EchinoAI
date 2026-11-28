<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo-light.svg" alt="EchinoAI" width="260">
  </picture>
</p>

<p align="center">
  Evidence-first staging of hydatid cysts from ultrasound reports.<br>
  It shows its evidence, says when it isn't sure, and leaves the decision to the doctor.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#results">Results</a> ·
  <a href="#project-layout">Project layout</a>
</p>

<p align="center">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <img alt="Runs offline" src="https://img.shields.io/badge/runs-offline%2C%20CPU%20only-brightgreen">
  <img alt="DATANYX'26, PS 1502" src="https://img.shields.io/badge/DATANYX'26-PS%201502-8250df">
</p>

<br>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/screenshot-dark.png">
    <img src="assets/screenshot-light.png" alt="EchinoAI staging a report as CE3b, with the stage card, fused probabilities and the three engine opinions" width="100%">
  </picture>
</p>
<p align="center"><sub><i>A CE3b report: every sign is traced back to the words that support it, and all three engines agree.</i></sub></p>

## Highlights

- Reads a free-text ultrasound or CT report. No images or GPU needed.
- Finds the WHO-IWGE signs and highlights the exact words behind each one, including negations such as "no daughter cysts".
- Stages the cyst as CL or CE1 to CE5, with CE3a and CE3b kept apart, and gives the phase.
- Gives a 90% conformal prediction set instead of a single label, and says which signs are missing from the report.
- Combines a WHO rule engine, a calibrated ML model and a Hopfield case memory, and flags any disagreement for expert review.
- Lists guideline management options with warnings, for the clinician to accept or override. Every decision is logged.

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/accuracy-dark.svg">
  <img src="assets/accuracy-light.svg" alt="Top-1 accuracy: WHO rules 67.3%, Hopfield memory 85.7%, EchinoAI on all cases 87.7%, ML model 88.4%, EchinoAI when CONFIDENT 96.9%" width="760">
</picture>

<sub><i>Top-1 accuracy on 560 held-out synthetic reports. EchinoAI calls 70% of them CONFIDENT and sends the rest for expert review.</i></sub>

| | Synthetic test (n = 560) | Hand-written hard cases (n = 25) |
|---|---|---|
| Accuracy when CONFIDENT | 96.9% | 100% |
| Cases called CONFIDENT | 70.2% | 64% |
| Conformal coverage (target 90%) | 92.7% | 96% |
| Average prediction-set size | 1.33 | 1.48 |
| Macro-F1 | 0.87 | 0.84 |

> [!NOTE]
> The organisers gave no dataset, so the training and test reports are synthetic, generated from the WHO-IWGE criteria. The hard cases are hand-written to be messy. Expect different numbers on real reports.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/stages-dark.svg">
  <img src="assets/stages-light.svg" alt="The seven WHO-IWGE stages: CL, CE1, CE2, CE3a, CE3b, CE4, CE5" width="100%">
</picture>

```mermaid
flowchart LR
    A[Report text] --> B[Sign extractor]
    B --> C[WHO rule engine]
    B --> D[ML model]
    B --> E[Hopfield memory]
    C --> F[Fusion and conformal set]
    D --> F
    E --> F
    F --> G[Status and management options]
    G --> H[Clinician sign-off]
```

1. **Sign extractor** (`lexicon.py`, `extract.py`) finds each WHO sign, its source words and whether it is present, absent or hedged.
2. **WHO rule engine** (`rules.py`) applies the consensus checklist and records which rule fired.
3. **ML model** (`model.py`) uses TF-IDF and the sign vector with logistic regression, temperature-scaled.
4. **Hopfield case memory** (`hopfield.py`) is a modern continuous Hopfield network ([Ramsauer et al., 2020](https://arxiv.org/abs/2008.02217)) that retrieves similar reference cases and flags novel ones.
5. **Fusion and conformal prediction** (`pipeline.py`, `conformal.py`) produce a stage set with 90% coverage and a status of CONFIDENT, NEEDS EXPERT REVIEW or INSUFFICIENT DATA.

## Quick start

```powershell
git clone https://github.com/Ray-5106/EchinoAI.git
cd EchinoAI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python eval.py
streamlit run app.py
```

On macOS or Linux, activate with `source .venv/bin/activate`. Open http://localhost:8501, pick a sample report in the sidebar and press **Analyse**. H04, H09 and H13 show a confident case, a vague one and a complicated one.

## Project layout

```
app.py                   Streamlit app, evidence highlights, sign-off, audit log
eval.py                  training and evaluation, writes logs/eval_results.json
image_model.py           CT image module for the Kaggle hydatid-cyst set (Kaggle GPU)
echostage/
  lexicon.py, extract.py   WHO signs, negation, evidence spans
  rules.py, treatment.py   WHO decision rules and management options
  model.py, hopfield.py    ML model and case memory
  conformal.py, pipeline.py  calibration, conformal sets, fusion, status
tests/hard_cases.csv     hand-written test reports
tools/make_readme_art.py regenerates the images in assets/
```

## Team

Team XLGAH, DATANYX'26 at MJCET, Hyderabad. Problem statement 1502: *Decoding Hydatid Cyst Stages for the Right Treatment*.

<sub>EchinoAI is decision support, not a diagnostic device. Every stage and treatment option is for review by a qualified clinician.</sub>
