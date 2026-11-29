<p align="center">
  <img src="assets/echinoai-logo.png" alt="EchinoAI logo" width="520">
  &nbsp;&nbsp;
  <img src="assets/tech-forge-logo.png" alt="Team Tech_Forge logo" width="260">
</p>
<p align="center"><sub>EchinoAI, made by Team Tech_Forge</sub></p>

<h3 align="center">EchinoAI: stage hydatid cysts right, with the evidence and an honest level of confidence</h3>

<p align="center">
  <a href="#the-story">The story</a> · <a href="#what-the-doctor-gets">What the doctor gets</a> · <a href="#how-echinoai-decides">How it decides</a> · <a href="#results">Results</a> · <a href="#run-it-yourself">Run it</a><br>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <img alt="Runs offline" src="https://img.shields.io/badge/runs-offline%2C%20CPU%20only-brightgreen">
  <img alt="DATANYX'26, PS 1502" src="https://img.shields.io/badge/DATANYX'26-PS%201502-8250df">
</p>

EchinoAI is a decision support tool for hydatid disease (cystic echinococcosis). It helps the doctor work out the WHO-IWGE stage of a cyst from the scan report and choose a treatment, and it always shows the evidence behind its answer and says honestly when it is not sure. The doctor makes every final decision. EchinoAI can also read the report PDF that a patient brings from VEYRA, a separate early-warning wearable made by our team, which lives in its own repository at [Ray-5106/VEYRA](https://github.com/Ray-5106/VEYRA).

## Why we built it

A hydatid cyst usually grows quietly for years, so many people only reach a hospital once it has already caused trouble. When they do, the treatment depends on the stage of the cyst, which goes from CL and CE1 up to CE5. A cyst can be treated with tablets, a drainage procedure called PAIR, surgery, or simply watched, and choosing the wrong one can harm the patient. In many hospitals the doctor only has a short written scan report, and most doctors outside big centres rarely see this disease.

Most AI work on hydatid cysts that we found only looks at images and returns one label, without explaining it or saying how sure it is. We wanted something different. We wanted a tool that reaches people earlier, reads the report the way a careful specialist would, shows its reasons, and admits what it does not know.

## The story

The easiest way to understand the project is to follow one person through it.

Ravi is a cattle handler in a district where hydatid disease is common, and he has been given a VEYRA wearable. Over the first days, the device learns his own normal pulse, oxygen level and skin temperature. It keeps his last 20 readings and his 20 most unusual readings, each with a date, and once in a while it asks him a few simple questions about how he feels.

After some time, VEYRA notices that his skin temperature has gone up on several evenings, and Ravi ticks "pain in the upper right belly" in the check-in. The device now shows **See a doctor** and explains why. With one tap on his phone, Ravi downloads a short report as a PDF and takes it with him to the hospital.

At the hospital, the doctor orders a CT scan. They then open EchinoAI on a laptop or in the Android app and upload the CT image, the written CT report and Ravi's VEYRA report. EchinoAI gives the stage of the cyst along with its evidence, how sure it is, and the treatment options. It also reads the VEYRA report and points out that the repeated fevers might mean the cyst is infected. The doctor checks this and confirms it with one button, and the treatment options change to the ones for a complicated cyst, which means surgery and no PAIR.

Finally, when the doctor signs off the case, EchinoAI learns from it, so the next report from that hospital is read a little better.

VEYRA and EchinoAI are separate products. They never talk to each other, and the only thing that passes between them is the PDF that Ravi carries to the doctor by hand.

```mermaid
flowchart LR
    A[VEYRA wearable: See a doctor] --> B[Patient downloads the report PDF]
    B --> C[Doctor uploads scan, report and PDF]
    C --> D[EchinoAI: stage, how sure, treatment]
    D --> E[Doctor confirms and signs off]
    E --> G[EchinoAI learns from the case]
```

## The VEYRA report

VEYRA is a wearable that makes its own Wi-Fi hotspot and serves its own small website to the wearer's phone, so it works even in a village with no internet. It learns the wearer's own normal pulse, oxygen and skin temperature, keeps the last 20 and the 20 most unusual readings, asks a short symptom check-in, and says **See a doctor** when warning signs appear. The wearer then downloads a report PDF. The readings are stored inside the PDF with a SHA-256 check, so EchinoAI can read them and can tell if the data was changed. The firmware, the website and the warning rules are all in the [VEYRA repository](https://github.com/Ray-5106/VEYRA).

A wearable cannot see a cyst, and we are careful to say so. What it can notice are the warning signs that come with complications, such as fever, low oxygen, or a sudden rise in pulse together with a drop in oxygen. The early symptoms, like belly pain, a lump or yellow eyes, come from the check-in.

## What the doctor gets

<p align="center"><img src="assets/echinoai-device-card.png" alt="EchinoAI stage card and VEYRA device report" width="100%"></p>

When a doctor analyses a case, EchinoAI gives three answers.

1. **The stage, with the evidence.** It shows the WHO-IWGE stage and highlights the exact words in the report that point to each sign. It also understands negations such as "no daughter cysts".
2. **How sure it is.** Instead of a single label, it gives a short set of possible stages that holds the true stage about 90% of the time. Each case is marked Confident, Needs expert review or Insufficient data, and when it is unsure it names the sign that would settle the question.
3. **The treatment options.** These follow the WHO-IWGE expert consensus and depend on the stage, the size of the cyst and any complications. The doctor can accept or override the result, and every decision is saved in a log.

When the doctor also uploads a VEYRA report, EchinoAI adds a card for it. The card shows how urgent the case looks, lists each finding with its dates, and explains what each one might mean. For example, repeated fevers suggest a possible infected cyst, and low oxygen means the lungs should be scanned too. If the report suggests a complication, the doctor can confirm it with one button, and the treatment options then switch to the ones for a complicated cyst. The device report never changes the stage itself, because WHO stages are defined only by imaging.

EchinoAI reads ultrasound, CT and MRI reports. Scan images can be uploaded too, and for CT an experimental image model gives a second opinion with a heat map. The written report always decides, for reasons explained in the results below.

## How EchinoAI decides

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/stages-dark.svg">
  <img src="assets/stages-light.svg" alt="The 7 WHO-IWGE stages" width="100%">
</picture>

First, a sign reader goes through the report and marks each WHO sign as present, absent or unclear, and it remembers the words that each sign came from. These signs are then passed to three separate engines that each give their own opinion.

- The **WHO rule engine** follows the expert checklist step by step, so every decision can be traced to a rule.
- The **ML model** reads the words of the report along with the signs and gives a probability for each stage. Its probabilities are calibrated so that it is not overconfident.
- The **Hopfield memory** compares the report with past cases whose stage is known, which is explained in the next section.

The three opinions are then combined, with 40% weight each for the rules and the ML model and 20% for the memory, and the weights are re-learned as the system learns from doctors. After that, a method called conformal prediction turns the combined scores into a set of stages that contains the true stage at least 90% of the time. If more than one stage is left in the set, or the engines disagree, the case goes to expert review. If the report has hardly any signs, it is marked as insufficient data. The whole decision runs on a normal CPU without the internet, and there is no large language model in it.

```mermaid
flowchart LR
    A[Report text] --> B[Sign reader]
    B --> C[WHO rule engine]
    B --> D[ML model]
    B --> E[Hopfield memory]
    C --> F[Combine + conformal set]
    D --> F
    E --> F
    F --> G[Stage, status and treatment options]
    G --> H[Doctor signs off]
```

### The Hopfield memory

A classic Hopfield network can only hold a few memories before they start to mix up. The modern version by [Ramsauer et al. (2020)](https://arxiv.org/abs/2008.02217) can hold a very large number of them, and its update step works the same way as attention in transformers. We use it as a memory of past reports and their confirmed stages.

Each report is turned into a vector, and when a new report $\xi$ arrives, it is compared with every stored report $X$ in one step.

```math
a = \mathrm{softmax}(\beta X \xi), \qquad \beta = 12
```

This one step gives three useful things. The weights $a$ show which stored reports the new one looks most like, so the closest three are shown to the doctor as similar past cases. Adding up the weights for each stage gives the memory's vote, which is its opinion in the combination above. And if even the closest stored report is not very similar, the case is flagged as unusual and sent for review. On its own, the memory gets 85.7% of the test reports right, and it takes only a few milliseconds on a normal CPU.

## It keeps learning, safely

Every case that a doctor signs off teaches EchinoAI something. The confirmed report joins the Hopfield memory straight away, and after every 10 confirmed reports a new model is trained in the background while the doctors keep working. A new version only goes live if it passes a fixed safety check. It must not be worse on our hardest test cases, it may lose at most half a point on the main test set, and its stage sets must still hold the true stage at least 90% of the time. Any version can be rolled back with one click.

EchinoAI only learns from doctors and never from its own guesses. If a doctor's answer goes against strong WHO evidence, that case waits until a second doctor agrees. Names, ID numbers, dates and phone numbers are removed from a report before it is stored, and scans are kept as pixels only.

Because each hospital runs EchinoAI on one small computer for years, the memory has to stay small. When it gets too big, it cleans itself. Near-identical cases are merged into one, and cases that the rest of the memory already handles well are removed first, oldest first. Rare stages and the hardest cases are always kept. Retraining uses a fixed-size, balanced sample of recent cases, so it takes the same few seconds after thousands of cases as it did after a hundred. Older cases move to a compressed archive instead of being deleted, and the doctors' sign-off log is never erased.

## Results

<img src="assets/card.svg" alt="EchinoAI results card" width="100%">

The organisers did not give us a dataset, so we built our own test material. We generated training and test reports from the WHO-IWGE criteria, and our team wrote 44 messy, tricky reports by hand. These numbers are therefore from synthetic and hand-written reports, and they will most likely be different on real hospital reports.

| | Synthetic reports (560) | Hand-written cases (44) |
|---|---|---|
| Right when it says Confident | 96.9% | 100% |
| Cases marked Confident | 70.2% | 59.1% |
| True stage inside the set (target 90%) | 92.7% | 97.7% |
| Right on the first guess | 87.7% | 90.9% |

In simple words, about 7 out of 10 reports get a Confident answer, and those answers are right about 97% of the time. The rest go to an expert, which is the safe thing to do.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/accuracy-dark.svg">
  <img src="assets/accuracy-light.svg" alt="Accuracy chart" width="760">
</picture>

EchinoAI also reads CT and MRI wording, such as "T2 hypointense rim" or "serpentine sign". On 14 hand-written CT and MRI cases it got all 14 right, and on 280 synthetic CT and MRI reports it was right 97.2% of the time when it said Confident. Adding this did not change the answer for any of the 604 ultrasound cases above.

To test learning, we pretended that a new hospital sent 120 CT-style reports written in wording EchinoAI had never seen, and we scored each one before the system learned its answer. It got 65% of the first 20 right and 80% of the last 20 right, and on the last 20 it was right 87% of the time when it said Confident. You can repeat this with `python tools/simulate_new_hospital.py`. When we shrank the memory by 46% with the clean-up, 98% of the answers stayed exactly the same and the accuracy did not change, which you can check with `python tools/test_memory_care.py`.

### About the image models

We were careful to test the image models in an honest way. Papers often report 92% to 100% on hydatid cyst images, but they usually split the images at random, so slices from the same patient end up in both the training and the test set. Lokesh tested our models the hard way instead.

The CT model uses 2,247 public CT images in 5 classes. When the images are split at random it scores 92% to 97%, but when one patient's slices are never in both sets, it scores 46%, compared with 30% from always guessing the most common class. It tells inactive cysts apart from the others 79% of the time, and its heat map sits on the cyst for 4 of the 5 classes. The MRI model was trained on 42 images from 9 published papers, and on papers it had never seen it scored 20%, which is worse than the 33% from guessing, so we do not use it. This is why images are only an experimental second opinion and the written report always decides.

## How it runs

Each part is built so that patient data stays where it belongs.

- **VEYRA** is a separate device that runs on its own with no internet. Its data stays on the device until the wearer downloads the PDF and hands it to the doctor.
- **EchinoAI** runs on one Raspberry Pi in the hospital. The Pi holds the models, the learning and the sign-off log, and it serves the EchinoAI website.
- **Doctors** open EchinoAI on a laptop on the hospital Wi-Fi, or in the Android app through a secure link to the Pi.

When many doctors use it at once, their requests wait in a short queue instead of failing. Every night the Pi makes a backup of what it has learned.

## On AWS (optional)

The Pi stays the server and works offline. With AWS turned on, every signed-off case also goes to our AWS account: the sign-off record into a **DynamoDB** database, and the de-identified report, the scan and the VEYRA report PDF the patient brought into a private, encrypted **S3** bucket. Uploads run in the background from a local queue, so a doctor never waits and nothing is lost when the Pi is offline. The website can also be served from **S3 + CloudFront**, with `/api` passed through to the Pi. VEYRA has its own separate website and nothing in common with this setup. Live on AWS: **https://d3r2rz0shwy2jf.cloudfront.net** (website on CloudFront, analyses run on the Pi). Step-by-step setup: [`deploy/aws/README.md`](deploy/aws/README.md). Test without an account: `python tools/test_aws.py`.

## Run it yourself

To run EchinoAI on a laptop, open PowerShell and run these commands.

```powershell
git clone -b web https://github.com/Ray-5106/EchinoAI.git
cd EchinoAI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r server/requirements.txt
python eval.py
python -m uvicorn server.api:app --port 8000
```

Then open http://localhost:8000, choose a scan type, paste a scan report and press **Analyse**. On macOS or Linux, activate the environment with `source .venv/bin/activate` instead.

The website only shows what a doctor needs. For a demo or for testing, open http://localhost:8000/?demo once instead. This adds example reports and our 58 test cases to the New case page, along with a Learning page. The cases H04, H09 and H13 are good to start with, because they show a clear case, a vague case and a complicated one. To hide these extras again, open the site with `?demo=0`.

### The website

The website works the same on a phone and a computer, and it is also what the Android app shows. Each page has its own title and description, so a bookmark or a shared link says where it points, and sharing the link on WhatsApp or LinkedIn shows a preview picture. A wrong link opens a proper "page not found" page instead of an error. The footer has the team's email and address, the [privacy policy](https://github.com/Ray-5106/EchinoAI/blob/web/web/public/privacy.html) and the [terms of use](https://github.com/Ray-5106/EchinoAI/blob/web/web/public/terms.html). EchinoAI sets no cookies and has no analytics or tracking, so there is no cookie banner.

The start page builds up line by line when it opens, pages fade in when you switch between them, and new results slide in after **Analyse**. Buttons and cards react when you hover with a mouse or press on a phone, and the top bar, cards and phone tab bar are frosted glass. If the phone or computer has "reduce motion" turned on, all of this movement switches off. The site also ships `robots.txt` (search engines may list the pages but not the API), `sitemap.xml` and a full set of icons for browsers and phones.

To try the VEYRA report, upload `tests/veyra_report_demo.pdf` next to a scan report, and check the reader with `python tools/test_device_report.py`. To set up the Raspberry Pi, run `WITH_TORCH=1 bash deploy/pi/pi_setup.sh` on the Pi, which installs everything and starts EchinoAI when the Pi boots.

## Project layout

```
server/                   the EchinoAI server that runs on the Raspberry Pi
web/                      the EchinoAI website (also used inside the Android app): pages, 404, privacy, terms, icons
android/                  the Android app
echostage/                the decision engine
  lexicon.py, extract.py    WHO signs, negations and the words behind them
  rules.py, treatment.py    WHO decision rules and treatment options
  model.py, hopfield.py     the ML model and the Hopfield memory
  conformal.py, pipeline.py calibration, conformal sets and how the engines are combined
  continual.py              learning from doctor sign-offs, with the safety check
  memory_care.py            keeps the memory small so it can learn for years
  learning.py, imaging.py   scan images: image models and the scan memory
  veyra_report.py           reads the VEYRA report PDF and turns it into findings
  cloud.py                  optional AWS link: sign-offs to DynamoDB, case files to S3, offline queue
deploy/pi/                setup and nightly backup for the Raspberry Pi
deploy/aws/               AWS: DynamoDB + S3 setup, turning it on for the Pi, website on CloudFront
tests/                    the hand-written test cases and a demo VEYRA report PDF
tools/                    test and demo scripts
app.py                    the older Streamlit version, kept as a backup
```

## Team

<p align="center"><img src="assets/tech-forge-logo.png" alt="Tech_Forge" width="420"></p>

We are Team Tech_Forge, and we built EchinoAI at DATANYX'26 in MJCET, Hyderabad, for problem statement 1502, *Decoding Hydatid Cyst Stages for the Right Treatment*. Monish S led the team and wrote the WHO rules, the treatment logic and the hard test cases. Lokesh R built the CT and MRI image models and the CT and MRI report wording. Rayhan Hameed built the app, the learning system, the Raspberry Pi server, the website and the VEYRA report reader. Darius A made the presentation. VEYRA, our separate wearable, grew out of our Round 1 prototype.

> **Not a diagnosis. Only to be used as a doctor's aid tool.** Every stage and treatment option that EchinoAI gives has to be checked by a qualified doctor.
