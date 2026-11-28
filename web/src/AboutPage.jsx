import React, { useState } from 'react'
import { Card, Stat, pct } from './ui.jsx'
import { DEMO } from './api.js'

const TABS = ['How to use', ...(DEMO ? ['Tested honestly'] : []), 'Limits of use', 'Privacy', 'Team']

export default function AboutPage({ meta }) {
  const [tab, setTab] = useState(TABS[0])
  const ev = meta?.eval
  return (
    <>
      <div className="about-hero"><img src="./echinoai-logo.png" alt="EchinoAI" /></div>
      <h2 className="page">About EchinoAI</h2>
      <p className="lead" style={{ display: 'block' }}>EchinoAI helps doctors stage hydatid cysts with the WHO-IWGE system and choose a treatment. It shows the
        words in the report behind every answer, says when it is not sure, and leaves the final decision to the doctor.</p>
      <div className="seg no-print" role="tablist" style={{ margin: '1rem 0 1.4rem', flexWrap: 'wrap', borderRadius: 24 }}>
        {TABS.map(t => <button key={t} role="tab" aria-selected={tab === t} aria-pressed={tab === t} onClick={() => setTab(t)}>{t}</button>)}
      </div>

      {tab === 'How to use' && (
        <div className="grid2">
          <Card title="Stage a case in four steps">
            <ol style={{ margin: 0, paddingLeft: '1.2rem' }}>
              <li>Open <b>New case</b> and choose the scan type: ultrasound, CT or MRI.</li>
              <li>Paste the written report. You can also add the scan image and the patient's VEYRA report PDF.</li>
              <li>Press <b>Analyse</b>. You get the stage, how sure EchinoAI is, the treatment options and the evidence.</li>
              <li>Accept or change the stage, add your name, and sign off. Your decision is saved and teaches EchinoAI.</li>
            </ol>
          </Card>
          <Card title="Reading the answer">
            <ul>
              <li><b>Confident</b> means the signs in the report clearly point to one stage.</li>
              <li><b>Needs expert review</b> means more than one stage is possible. EchinoAI tells you which sign would settle it.</li>
              <li><b>Insufficient data</b> means the report does not describe enough signs to stage the cyst.</li>
              <li>A VEYRA report never changes the stage. It can flag a possible complication for you to confirm, and how urgent the case is.</li>
            </ul>
          </Card>
          <Card title="After treatment">
            <ul>
              <li>For high-risk cysts, press <b>Start VEYRA monitoring</b> to watch the patient with the wearable.</li>
              <li>The <b>Monitoring</b> page shows the patient's readings and any alerts.</li>
            </ul>
          </Card>
          <Card title="Where it runs">
            <ul>
              <li>EchinoAI runs on a small computer inside the hospital, so patient data stays there.</li>
              <li>Use it on a laptop on the hospital Wi-Fi, or in the EchinoAI Android app.</li>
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

      {tab === 'Limits of use' && (
        <Card>
          <ul>
            <li>Research prototype for clinical decision support. Not a medical device and not a diagnosis.</li>
            <li>Trained and tested on synthetic reports; it needs validation on real, de-identified hospital reports.</li>
            <li>WHO-IWGE stages are defined on ultrasound; CT and MRI signs are mapped to the same stages.</li>
            <li>The CT image model is only an experimental second opinion: on new patients it is right 46% of the time. The written report decides.</li>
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

      {tab === 'Team' && (
        <div className="grid2">
          <Card>
            <div className="team-logo"><img src="./tech-forge-logo.png" alt="Team Tech_Forge" /></div>
            <h3 style={{ marginTop: '.6rem' }}>Team Tech_Forge · DATANYX'26, MJCET · PS 1502</h3>
            <div className="rowi"><div>Monish S<small>team lead · WHO rules, treatment logic, test cases</small></div></div>
            <div className="rowi"><div>Lokesh R<small>CT and MRI image models, CT and MRI report wording</small></div></div>
            <div className="rowi"><div>Rayhan Hameed<small>app, learning system, Raspberry Pi server, websites, VEYRA link</small></div></div>
            <div className="rowi"><div>Darius A<small>presentation</small></div></div>
          </Card>
          <Card title="Sources">
            <ul>
              <li>Brunetti E, Kern P, Vuitton DA; WHO-IWGE. Expert consensus for the diagnosis and treatment of cystic and alveolar echinococcosis in humans. <i>Acta Tropica</i> 2010;114:1–16.</li>
              <li>WHO guidelines for the treatment of patients with cystic echinococcosis, 2025.</li>
              <li>Royal College of Physicians. National Early Warning Score (NEWS) 2, 2017 (partial: 3 of 6 parameters).</li>
              <li>CT images: public Kaggle dataset tahamu/hydatid-cyst. MRI images: Bioengineering 2025 supplementary data (not used in the app).</li>
            </ul>
          </Card>
        </div>
      )}
    </>
  )
}
