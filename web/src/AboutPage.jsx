import React, { useState } from 'react'
import { Card, Stat, pct } from './ui.jsx'

const TABS = ['How it works', 'Tested honestly', 'Limitations', 'Privacy', 'Team and sources']

export default function AboutPage({ meta }) {
  const [tab, setTab] = useState(TABS[0])
  const ev = meta?.eval
  return (
    <>
      <h2 className="page">About EchinoAI</h2>
      <div className="seg no-print" role="tablist" style={{ margin: '1rem 0 1.4rem', flexWrap: 'wrap', borderRadius: 24 }}>
        {TABS.map(t => <button key={t} role="tab" aria-selected={tab === t} aria-pressed={tab === t} onClick={() => setTab(t)}>{t}</button>)}
      </div>

      {tab === 'How it works' && (
        <div className="grid2">
          <Card title="Stage 1 · staging with evidence">
            <ul>
              <li><b>Sign reader:</b> finds the WHO-IWGE signs in the report, including negations (“no daughter cysts”) and hedges (“possible”).</li>
              <li><b>Three engines:</b> a WHO rule checklist, an ML text model (calibrated), and a Hopfield memory of similar confirmed cases.</li>
              <li><b>Conformal prediction:</b> instead of one guess, a set of stages that contains the true one about 90% of the time.</li>
              <li><b>Honest status:</b> Confident, Needs expert review, or Insufficient data, each with the reason.</li>
              <li><b>Guideline options</b> for the stage (albendazole, PAIR, surgery, watch-and-wait) with contraindication warnings.</li>
            </ul>
          </Card>
          <Card title="Stage 2 · follow-up with VEYRA">
            <ul>
              <li>The stage decides who needs watching and what for: rupture, allergic reaction after PAIR or surgery, lung cysts, fever at home on albendazole.</li>
              <li>The Raspberry Pi sends that profile to the VEYRA wearable over local Wi-Fi.</li>
              <li>VEYRA learns each patient's own normal and alerts only when signs agree.</li>
            </ul>
          </Card>
          <Card title="It keeps learning, safely">
            <ul>
              <li>Doctor sign-offs teach the model, with text de-identified first.</li>
              <li>New versions must pass a fixed safety gate, and can be rolled back.</li>
              <li>Suspicious overrides wait for a second clinician; a drift alert fires if doctors keep disagreeing.</li>
            </ul>
          </Card>
          <Card title="Runs on our own hardware">
            <ul>
              <li>The whole backend runs on a Raspberry Pi 4: no cloud, works on a local hotspot.</li>
              <li>The same interface runs as this website and as the EchinoAI Android app.</li>
            </ul>
          </Card>
        </div>
      )}

      {tab === 'Tested honestly' && ev && (
        <>
          <div className="grid4">
            <Stat value={pct(ev.synthetic_test.accuracy_on_confident, 1)}>right when it says Confident</Stat>
            <Stat value={pct(ev.synthetic_test.conformal_coverage, 1)}>coverage of the 90% set</Stat>
            <Stat value={pct(ev.synthetic_test.confident_rate)}>of cases called Confident</Stat>
            <Stat value={`${ev.hard_cases.n}`}>hand-written hard cases · {pct(ev.hard_cases.accuracy_on_confident)} right when Confident</Stat>
          </div>
          <div className="warn" style={{ marginTop: '1rem' }}><b>Synthetic data.</b> The main test set (n={ev.synthetic_test.n}) is generated reports, and the {ev.hard_cases.n} hard cases are hand-written by our team.
            These numbers show the method works as designed. They are not clinical accuracy.</div>
          <Card title="CT image model: what happened when we tested it properly" style={{ marginTop: '1rem' }}>
            <div className="scroll"><table className="table">
              <thead><tr><th>How the test was split</th><th>Accuracy</th></tr></thead>
              <tbody>
                <tr><td>By image (slices of one patient in both train and test)</td><td>92–97%</td></tr>
                <tr><td>By look-alike groups</td><td>about 47%</td></tr>
                <tr><td><b>By patient</b>, frozen features + SVM</td><td>about 32% (always guessing the commonest class: 30%)</td></tr>
                <tr><td><b>By patient</b>, fine-tuned EfficientNet-B0 (used in the app)</td><td><b>about 46%</b> (macro-F1 0.40) · inactive vs not inactive: <b>79%</b></td></tr>
              </tbody>
            </table></div>
            <p>The 97% was leakage: neighbouring slices of the same patient look alike. When each patient is kept on one side of the split, accuracy falls to
              46% at best. So the image model is shown only as an experimental opinion and never decides the stage. 2,247 public CT images, about 119 reconstructed patients,
              folder-to-stage mapping assumed (Gharbi I–V).</p>
            <p style={{ marginBottom: 0 }}><b>Where it looks (Grad-CAM):</b> on the cyst for 4 of the 5 classes, but for CE4 it looks at the kidneys and spine, a sign it learned
              a shortcut from the scans rather than the cyst. That is another reason the report, not the image, decides.</p>
          </Card>
        </>
      )}

      {tab === 'Limitations' && (
        <Card>
          <ul>
            <li>Research prototype for clinical decision support. Not a medical device and not a diagnosis.</li>
            <li>Trained and tested on synthetic reports; it needs validation on real, de-identified hospital reports.</li>
            <li>WHO-IWGE stages are defined on ultrasound; CT and MRI signs are mapped to the same stages.</li>
            <li>The CT image model does not generalise to new patients yet (see Tested honestly).</li>
            <li>VEYRA uses hobby sensors; readings are noisy and thresholds are prototype values, not clinical ones.</li>
          </ul>
        </Card>
      )}

      {tab === 'Privacy' && (
        <Card>
          <ul>
            <li>Everything runs on our Raspberry Pi. Reports, scans and vitals are not sent to any cloud service.</li>
            <li>The audit log keeps the time, the clinician name typed, the first 300 characters of the report, the system's stage and status, the decision and the reason.</li>
            <li>Text used for learning is de-identified first with basic pattern rules (labelled fields like "Name:" or "MRN:", titled names like "Mr Kumar", IDs, dates and phone numbers). It is not perfect, so don't rely on it. Names printed on images cannot be removed automatically: crop them out.</li>
            <li>The wearable only ever sees a random code like EA-7K2QM, never a name.</li>
            <li>Please do not enter real patient names or hospital IDs in this demo.</li>
          </ul>
          <p style={{ marginBottom: 0 }}><a href="./privacy.html">Full privacy policy</a></p>
        </Card>
      )}

      {tab === 'Team and sources' && (
        <div className="grid2">
          <Card title="Team XLGAH · DATANYX'26, MJCET · PS 1502">
            <div className="rowi"><div>Monish S<small>lead · WHO rules, lexicon, treatment, hard test cases</small></div></div>
            <div className="rowi"><div>Lokesh R<small>CT image AI</small></div></div>
            <div className="rowi"><div>Rayhan Hameed<small>app, ML, integration, Raspberry Pi backend</small></div></div>
            <div className="rowi"><div>Darius A<small>slides</small></div></div>
          </Card>
          <Card title="Sources">
            <ul>
              <li>Brunetti E, Kern P, Vuitton DA; WHO-IWGE. Expert consensus for the diagnosis and treatment of cystic and alveolar echinococcosis in humans. <i>Acta Tropica</i> 2010;114:1–16.</li>
              <li>WHO guidelines for the treatment of patients with cystic echinococcosis, 2025.</li>
              <li>Royal College of Physicians. National Early Warning Score (NEWS) 2, 2017 (partial: 3 of 6 parameters).</li>
              <li>CT images: public Kaggle dataset tahamu/hydatid-cyst.</li>
            </ul>
          </Card>
        </div>
      )}
    </>
  )
}
