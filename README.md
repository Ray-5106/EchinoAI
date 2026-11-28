<p align="center"><img src="assets/hero.svg" alt="EchinoAI" width="100%"></p>

<p align="center">
<b>EchinoAI × VEYRA</b>: find hydatid disease early, stage it right, watch the patient after.<br>
The VEYRA wearable tells high-risk people when to see a doctor. EchinoAI reads the scan report, works out the WHO-IWGE stage with the exact words it used, says honestly when it is not sure, and leaves the final decision to the doctor.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> · <a href="#how-it-works">How it works</a> · <a href="#the-modern-hopfield-network">Hopfield memory</a> · <a href="#results">Results</a><br>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <img alt="Runs offline" src="https://img.shields.io/badge/runs-offline%2C%20CPU%20only-brightgreen">
  <img alt="DATANYX'26, PS 1502" src="https://img.shields.io/badge/DATANYX'26-PS%201502-8250df">
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshot-dark.png">
  <img src="assets/screenshot-light.png" alt="EchinoAI app" width="100%">
</picture>
<p align="center"><sub><i>Here the app is staging a CE3b report, and since all 3 engines agree on the stage, it marks the case as CONFIDENT.</i></sub></p>

## The story

1. **VEYRA is given to people at high risk** of hydatid disease (cystic echinococcosis): cattle, sheep and goat handlers, slaughterhouse workers, families with dogs, people in endemic districts. It learns the wearer's own normal pulse, oxygen and skin temperature.
2. **It keeps the last 20 readings and the 20 most unusual ones**, with dates, takes a short symptom check-in, and says **See a doctor** (or **Go to a doctor today**) when warning signs appear. It runs its own website: the phone joins the device's Wi-Fi, no internet needed. See [hardware/](hardware/).
3. **The wearer downloads a report PDF** and takes it to the doctor with their scan.
4. **The doctor uploads the CT (or ultrasound / MRI) scan, its report and the VEYRA PDF into EchinoAI**: on a laptop in the hospital, or in the Android app.
5. **EchinoAI gives three answers**: the WHO stage with its evidence, how sure it is (a 90% prediction set + Confident / Needs expert review / Insufficient data), and the guideline treatment options. The **VEYRA report is a decision factor around the stage**: it flags a possible complication for the doctor to confirm, the urgency, and whether to image the lungs. It never changes the stage.
6. **After treatment, VEYRA watches the patient** (24–48 h after PAIR or surgery) for an allergic reaction or rupture, starting from their own normal.
7. **Every doctor sign-off teaches EchinoAI**, behind a safety gate, and the case memory cleans itself so it can keep learning for years on one Raspberry Pi per hospital.

A wearable cannot see a cyst: VEYRA catches the warning signs of complications (fever, low oxygen, an allergic reaction) and the symptoms people report. Test reports are synthetic or hand-written; see [Results](#results) for the honest numbers.

## Why we built it

Most of the AI work on hydatid cysts that we came across only looks at images and gives back a single label, without explaining why or saying how sure it is. In many hospitals, though, the doctor often only has a short written description of the cyst, and the stage is what decides whether the patient gets tablets, a drainage procedure or surgery. So we wanted to build a tool that works directly from the report text and is honest about what it does not know.

## What it does

- It reads the text of an ultrasound or CT report, so it does not need any images or a GPU to run.
- It finds the WHO-IWGE signs in the report and highlights the words behind each of them, and it also understands negations such as "no daughter cysts".
- It gives the stage as CL or CE1 to CE5, keeping CE3a and CE3b apart, along with the phase of the cyst.
- Instead of a single label, it gives a set of possible stages that contains the true stage about 90% of the time, and it lists the signs that are missing from the report.
- It shows the management options from the guidelines along with their warnings, and the doctor can then accept or override the result, with every decision being saved to a log.
- **It keeps learning from the doctors who use it.** A confirmed report joins the case memory at once; every 10 confirmed reports a new model is trained and goes live only if it passes a safety gate on a fixed test set. It never learns from its own guesses, an override that contradicts strong WHO evidence waits for a second clinician, and every version can be rolled back.
- **Stage 2: it tells our Round 1 VEYRA wearable who to watch and what to watch for.** Ruptured cysts, lung cysts and patients going for PAIR or surgery get a monitoring profile; VEYRA learns the patient's own normal pulse, SpO2 and skin temperature, and alerts (with an SMS over 4G) when the signs of an allergic reaction or infection appear. See [hardware/](hardware/).

> [!NOTE]
> **Continuous learning, measured honestly.** A simulated "new hospital" sent 120 CT-style reports in wording the rule engine was never written for. Scoring each report *before* EchinoAI saw the doctor's stage: first 20 reports 65% right (82% right when Confident, Confident on 55%); last 20 reports 80% right (87% right when Confident, Confident on 75%); hard cases stayed 100% right when Confident in every version that went live. Repeatable run: `python tools/simulate_new_hospital.py` (synthetic reports). The case memory cleans itself so it can learn forever on the Pi (`echostage/memory_care.py`): shrinking it by 46% left 98% of answers unchanged and accuracy the same (`python tools/test_memory_care.py`).

## Results

<img src="assets/card.svg" alt="EchinoAI results card" width="100%">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/accuracy-dark.svg">
  <img src="assets/accuracy-light.svg" alt="Accuracy chart" width="760">
</picture>

<sub><i>This chart shows the Top-1 accuracy on 560 test reports that were kept aside during training. Overall, EchinoAI gets 87.7% of them right, but on the 70% of cases that it marks as CONFIDENT this goes up to 96.9%, and the remaining cases are sent for expert review.</i></sub>

| | Synthetic test (n = 560) | Hand-Written cases (n = 44) |
|---|---|---|
| Accuracy when CONFIDENT | 96.9% | 100% |
| Cases marked CONFIDENT | 70.2% | 59.1% |
| Conformal coverage (target 90%) | 92.7% | 97.7% |
| Average size of the stage set | 1.33 | 1.27 |
| Macro-F1 | 0.87 | 0.93 |

CT and MRI report wording (Lokesh): 14 hand-written CT/MRI cases (M01–M14) 14/14 right (100% right when Confident);
280 synthetic CT/MRI reports 97.2% right when Confident, 80.7% top-1, 88.6% coverage. Adding the CT/MRI wording changed
none of the 604 ultrasound cases above.
MRI *image* model: 42 MRI images from 9 published papers; tested on papers it never saw it was right 20% of the time
(guessing: 33%), so it is **not used** in the app: MRI is staged from the report.

> [!NOTE]
> Since the organisers did not provide a dataset, we generated the training and test reports ourselves from the WHO-IWGE criteria, and we also wrote 44 messy cases by hand (including CT and MRI wording) to test it properly. Because of this, the numbers will most likely be different on real hospital reports.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/stages-dark.svg">
  <img src="assets/stages-light.svg" alt="The 7 WHO-IWGE stages" width="100%">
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
    G --> H[Clinician Sign-Off]
```

First, the sign extractor goes through the report and marks each WHO sign as present, absent or unclear, together with the words that it came from. These signs are then passed on to 3 separate engines. The WHO rule engine follows the consensus checklist step by step, the ML model uses TF-IDF features and the sign vector with logistic regression, and the Hopfield memory compares the report with the reference cases that it has stored, which is explained in the next section. The ML probabilities are calibrated with temperature scaling, $p = \mathrm{softmax}(z/T)$, so that the model is not overconfident, and then the outputs of the 3 engines are combined as follows.

```math
p(s) = 0.4\,p_{\text{rules}}(s) + 0.4\,p_{\text{ML}}(s) + 0.2\,p_{\text{memory}}(s)
```

After this, we use split conformal prediction to turn the combined probabilities into a set of stages,

```math
C(x) = \{\, s : p(s \mid x) \ge 1 - \hat{q} \,\}
```

where $\hat{q}$ is found on a separate calibration set so that $C(x)$ contains the true stage at least 90% of the time. If more than one stage is left in the set, or if the engines do not agree with each other, the report is marked as NEEDS EXPERT REVIEW, and if hardly any signs are found at all, it is marked as INSUFFICIENT DATA.

## The modern Hopfield network

A classic Hopfield network stores binary patterns, and it can only hold a small number of them before the memories start to mix up, so it would not really be useful for us. The modern, continuous version by [Ramsauer et al. (2020)](https://arxiv.org/abs/2008.02217) fixes this, since it can store a very large number of patterns and its update rule turns out to be the same as the attention used in transformers. In EchinoAI, we use it as a case memory that remembers past reports along with their confirmed stages.

To do this, each report is first turned into a vector that combines a short summary of its words (TF-IDF reduced with SVD) with its WHO sign vector. The 1,680 training reports are stored as the rows of a matrix $X$, and when a new report $\xi$ comes in, it is compared with all of them in a single step.

```math
a = \mathrm{softmax}(\beta X \xi), \qquad \xi^{\text{new}} = X^{\top} a, \qquad \beta = 12
```

This single step gives us 3 useful things. Firstly, the attention weights $a$ tell us which stored reports the new one looks most like, so the top 3 are shown in the app as similar past cases, which is the kind of evidence that doctors already trust. Secondly, by adding up the attention that falls on each stage, we get a memory vote,

```math
p_{\text{memory}}(s) = \sum_{i} a_i \, [\, y_i = s \,]
```

which is used as the third opinion in the fusion above. Thirdly, if even the closest stored report is not very similar, the case is flagged as novel and sent for expert review. We set this limit at the 2nd percentile of the best match similarity on the calibration reports, so only about 2% of normal reports would cross it by chance. The app also shows the Hopfield energy of the report,

```math
E(\xi) = -\frac{1}{\beta}\log\sum_{i} \exp\!\left(\beta\, x_i^{\top}\xi\right) + \frac{1}{2}\,\xi^{\top}\xi
```

where a lower energy simply means that the report sits close to something that is already in memory. On its own, the memory gets 85.7% of the test reports right, and since the whole thing is basically one matrix multiplication, it runs in a few milliseconds on a normal CPU.

## Quick start

To run it on your own laptop, you can follow these steps in PowerShell.

```powershell
git clone https://github.com/Ray-5106/EchinoAI.git
cd EchinoAI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python eval.py
streamlit run app.py
```

On macOS or Linux, you just need to activate the environment with `source .venv/bin/activate` instead. After that, open http://localhost:8501, pick one of the sample reports from the sidebar and press **Analyse**. We would suggest trying H04, H09 and H13 first, since they show a clear case, a vague case and a complicated case.

## Project layout

```
app.py                     the Streamlit app, with evidence highlights and the audit log
eval.py                    trains the model and writes the results to logs/eval_results.json
image_model.py             image module for the Kaggle hydatid cyst CT set (runs on a Kaggle GPU)
echostage/
  lexicon.py, extract.py     WHO signs, negations and evidence spans
  rules.py, treatment.py     WHO decision rules and management options
  model.py, hopfield.py      ML model and Hopfield case memory
  conformal.py, pipeline.py  calibration, conformal sets, learned fusion weights and status
  continual.py               continuous learning from doctor sign-offs (gate, versions, rollback, quarantine)
  learning.py                ever-learning scan image memory
  monitor.py                 Stage 2: monitoring profiles, learned patient baseline, alerts, MQTT link to VEYRA
hardware/                  VEYRA ESP32-S3 firmware template + MQTT contract
tests/hard_cases.csv       the hand written test reports
tools/                     README art, simulate_new_hospital.py (learning curve)
```

## Team

We are Team XLGAH, and we built EchinoAI at DATANYX'26 in MJCET, Hyderabad, for problem statement 1502, *Decoding Hydatid Cyst Stages for the Right Treatment*. Please keep in mind that EchinoAI is only meant to support decisions and is not a diagnostic device, so every stage and treatment option that it gives has to be checked by a qualified clinician.
