"""Stage 2: link EchinoAI to the Round 1 VEYRA wearable (ESP32-S3 + MAX30102 + MLX90614 + MPU6050 + GSR + A7670C 4G).

EchinoAI decides WHO to watch and WHAT to watch for; VEYRA watches.

  EchinoAI result ──► monitoring profile (JSON) ──MQTT──► VEYRA (OLED shows profile, samples vitals)
  VEYRA vitals / SOS ──MQTT──► EchinoAI Monitoring tab (live chart, alerts)   + direct SMS from the A7670C

Why these profiles (stage → risk):
  - Complicated cyst (rupture / infection / biliary communication): rupture can cause anaphylaxis, cholangitis
    → watch SpO2 + pulse + temperature, 72 h, high priority.
  - Active cyst going for PAIR / catheterisation / surgery (CE1, CE3a ≥5 cm; CE2, CE3b): spillage of cyst fluid
    can cause anaphylaxis → 48 h post-procedure profile, SpO2 + pulse first.
  - Lung cyst: rupture shows up as falling oxygen first → SpO2 first.
  - Small active cyst on albendazole at home: daily temperature + reminders for the blood tests the doctor sets.
  - Inactive (CE4/CE5) or CL: no wearable needed, just a follow-up scan reminder.

Scoring:
  - Partial NEWS2 (Royal College of Physicians 2017): uses 3 of its 6 parameters (SpO2 scale 1, pulse,
    temperature). We do NOT have respiration rate, blood pressure or consciousness, so it is a partial score.
  - Continuous learning on the patient side: each patient's own baseline (EWMA mean and spread) is learned from
    their first readings and keeps updating ONLY while readings are normal (it never learns from an alarm,
    for the same reason EchinoAI never learns from its own guesses).
  - Multi-sensor agreement (Round 1 idea): an anaphylaxis pattern needs pulse UP and SpO2 DOWN together.
  - MLX90614 reads SKIN temperature (lower than core), so fever = rise from the patient's own baseline,
    not a fixed 38 °C.

Hobby sensors, not medical grade. Prototype thresholds, not clinical ones. Say so on screen and slides.
"""
import json
import math
import os
import queue
import random
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta

BROKER = os.environ.get("ECHINOAI_MQTT_HOST", "broker.hivemq.com")
PORT = int(os.environ.get("ECHINOAI_MQTT_PORT", "1883"))
TOPIC = "echinoai/v1/{patient}/{kind}"          # kind: profile (retained, app→device) | vitals | alert (device→app)


def new_patient_code():
    """Random pseudonymous code shown on the device. Never a name or hospital ID (public broker)."""
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    return "EA-" + "".join(secrets.choice(alphabet) for _ in range(5))


# ---------------- Stage 1 → Stage 2: the monitoring profile ----------------
SENSORS = {"spo2": "SpO2 (MAX30102)", "hr": "Pulse (MAX30102)", "skin_temp": "Skin temperature (MLX90614)",
           "motion": "Fall / motion (MPU6050)", "gsr": "Sweating (GSR, supporting sign only)", "gps": "Location (NEO-6M)"}


def monitoring_profile(result, procedure_planned=None):
    """EchinoAI analyze() output → what VEYRA should watch. Returns None-risk profile for inactive cysts."""
    stage = result.get("stage") or result.get("most_likely")
    signs = result.get("signs", {})
    size = result.get("size_cm")
    loc = (result.get("location") or "liver") or "liver"
    complicated = bool(signs.get("is_complicated"))
    active = stage in ("CE1", "CE2", "CE3a", "CE3b")
    if procedure_planned is None:
        procedure_planned = stage in ("CE2", "CE3b") or (stage in ("CE1", "CE3a") and (size or 0) >= 5)

    why = []
    if complicated:
        key, risk, hours = "rupture_watch", "HIGH", 72
        priority = ["spo2", "hr", "skin_temp", "motion", "gps"]
        why.append("Complication reported (rupture / infection / biliary communication): watch for anaphylaxis and cholangitis")
    elif loc == "lung" and active:
        key, risk, hours = "lung_cyst", "HIGH", 72
        priority = ["spo2", "hr", "skin_temp", "motion"]
        why.append("Active lung cyst: a rupture shows up first as falling oxygen")
    elif active and procedure_planned:
        key, risk, hours = "post_procedure", "HIGH", 48
        priority = ["spo2", "hr", "skin_temp", "gsr", "motion"]
        why.append(f"Active {stage} cyst likely to need PAIR / catheterisation / surgery: cyst fluid spill can cause "
                   "anaphylaxis, so watch the first 48 h after the procedure")
    elif active:
        key, risk, hours = "albendazole_home", "MEDIUM", 24 * 28
        priority = ["skin_temp", "hr", "motion"]
        why.append(f"Small active {stage} cyst usually treated with albendazole at home: daily temperature, "
                   "and reminders for the blood tests the doctor sets")
    else:
        key, risk, hours = "follow_up_only", "LOW", 0
        priority = []
        why.append("Inactive or undetermined cyst: no wearable needed, set a follow-up scan reminder")

    profile = {
        "profile": key, "risk": risk, "stage": stage, "location": loc, "hours": hours,
        "until": (datetime.now() + timedelta(hours=hours)).isoformat(timespec="minutes") if hours else None,
        "sample_s": 5 if risk == "HIGH" else 60,
        "priority": priority, "why": why,
        "thresholds": {
            "spo2_low": 92, "spo2_drop": 4,              # % absolute, and drop from own baseline
            "hr_high": 120, "hr_rise_pct": 30,            # bpm, and % rise from own baseline
            "hr_low": 45,
            "skin_temp_rise": 1.0,                        # °C above own baseline (skin, not core)
            "z_alert": 3.0, "sustain": 3,                 # samples in a row before alarming
        },
        "sms_on": ["RED"] if risk != "LOW" else [],
        "next_scan": _next_scan(stage, complicated),
        "disclaimer": "Prototype with hobby sensors; not a medical device; thresholds are not clinical.",
    }
    return profile


def _next_scan(stage, complicated):
    if complicated:
        return "As the surgical team decides"
    if stage in ("CE4", "CE5"):
        return "Follow-up imaging in 6-12 months (inactive cysts can reactivate)"
    if stage in ("CE1", "CE2", "CE3a", "CE3b"):
        return "Follow-up imaging after treatment, as the doctor sets (often 1, 3, 6 months)"
    return "Repeat imaging by an experienced operator (stage not settled)"


def device_payload(profile, patient):
    """Compact JSON the ESP32 parses (keep it small: ArduinoJson static buffer)."""
    t = profile["thresholds"]
    return {"p": patient, "prof": profile["profile"], "risk": profile["risk"], "st": profile["stage"],
            "s": profile["sample_s"], "h": profile["hours"],
            "th": {"spo2": t["spo2_low"], "dspo2": t["spo2_drop"], "hr": t["hr_high"], "dhr": t["hr_rise_pct"],
                   "hrl": t["hr_low"], "dt": t["skin_temp_rise"], "n": t["sustain"]},
            "watch": profile["priority"][:4]}


# ---------------- scoring ----------------
def news2_partial(spo2=None, hr=None, temp_core=None):
    """NEWS2 sub-scores for the 3 parameters we can measure. Returns (total, {param: score})."""
    sc = {}
    if spo2 is not None:
        sc["spo2"] = 3 if spo2 <= 91 else 2 if spo2 <= 93 else 1 if spo2 <= 95 else 0
    if hr is not None:
        sc["hr"] = 3 if hr <= 40 else 1 if hr <= 50 else 0 if hr <= 90 else 1 if hr <= 110 else 2 if hr <= 130 else 3
    if temp_core is not None:
        sc["temp"] = 3 if temp_core <= 35.0 else 1 if temp_core <= 36.0 else 0 if temp_core <= 38.0 else 1 if temp_core <= 39.0 else 2
    return sum(sc.values()), sc


class Baseline:
    """Per-patient learned normal: EWMA mean/variance, updated only when the reading is not alarming."""
    def __init__(self, alpha=0.02, warmup=12):
        self.alpha, self.warmup = alpha, warmup
        self.n, self.mu, self.var = 0, None, None

    def z(self, x):
        if self.n < self.warmup or self.var is None:
            return 0.0
        return (x - self.mu) / math.sqrt(max(self.var, 1e-6))

    def update(self, x):
        if self.mu is None:
            self.mu, self.var = float(x), 1.0
        else:
            a = 1.0 / (self.n + 1) if self.n < self.warmup else self.alpha
            d = x - self.mu
            self.mu += a * d
            self.var = (1 - a) * (self.var + a * d * d)
        self.n += 1

    @property
    def ready(self):
        return self.n >= self.warmup


class Monitor:
    """Feed it VEYRA samples; it learns the patient's baseline and raises alerts."""
    def __init__(self, profile):
        self.profile = profile
        self.th = profile["thresholds"]
        self.base = {k: Baseline() for k in ("hr", "spo2", "skin_temp")}
        self.history = deque(maxlen=720)
        self.alerts = []
        self._streak = 0
        self.level = "GREEN"

    def ingest(self, s):
        hr, spo2, tskin = s.get("hr"), s.get("spo2"), s.get("skin_temp")
        th, b = self.th, self.base
        reasons = []
        if spo2 is not None and spo2 < th["spo2_low"]:
            reasons.append(f"SpO2 {spo2:.0f}% below {th['spo2_low']}%")
        if spo2 is not None and b["spo2"].ready and b["spo2"].mu - spo2 >= th["spo2_drop"]:
            reasons.append(f"SpO2 down {b['spo2'].mu - spo2:.0f} points from this patient's normal ({b['spo2'].mu:.0f}%)")
        if hr is not None and hr > th["hr_high"]:
            reasons.append(f"pulse {hr:.0f} above {th['hr_high']}")
        if hr is not None and hr < th["hr_low"]:
            reasons.append(f"pulse {hr:.0f} below {th['hr_low']}")
        if hr is not None and b["hr"].ready and hr > b["hr"].mu * (1 + th["hr_rise_pct"] / 100):
            reasons.append(f"pulse up {100 * (hr / b['hr'].mu - 1):.0f}% from this patient's normal ({b['hr'].mu:.0f})")
        if tskin is not None and b["skin_temp"].ready and tskin - b["skin_temp"].mu >= th["skin_temp_rise"]:
            reasons.append(f"skin temperature up {tskin - b['skin_temp'].mu:.1f} °C from this patient's normal")
        if s.get("fall"):
            reasons.append("fall detected")
        if s.get("sos"):
            reasons.append("SOS button pressed")

        hr_up = hr is not None and b["hr"].ready and b["hr"].z(hr) > 2 and hr >= b["hr"].mu * 1.2
        spo2_down = spo2 is not None and b["spo2"].ready and b["spo2"].z(spo2) < -2 and b["spo2"].mu - spo2 >= 3
        pattern = None
        if hr_up and spo2_down:
            pattern = "Pulse up AND oxygen down together: possible allergic reaction (anaphylaxis) pattern"
        temp_core = tskin + 3.0 if tskin is not None else None   # rough skin→core offset, prototype only
        total, sub = news2_partial(spo2, hr, temp_core if (tskin is not None and b["skin_temp"].ready
                                                          and tskin - b["skin_temp"].mu >= th["skin_temp_rise"]) else None)

        alarming = bool(reasons) or total >= 3
        self._streak = self._streak + 1 if alarming else 0
        sustained = self._streak >= th["sustain"]
        if s.get("sos") or s.get("fall") or (sustained and (pattern or total >= 5 or 3 in sub.values())):
            level = "RED"
        elif sustained or total >= 3:
            level = "AMBER"
        else:
            level = "GREEN"
        if not alarming:                                  # learn only from normal readings, and refuse slow drift
            for k, v in (("hr", hr), ("spo2", spo2), ("skin_temp", tskin)):
                if v is not None and abs(b[k].z(v)) < 2.5:
                    b[k].update(v)
        if level != "GREEN" and (level != self.level or not self.alerts):
            self.alerts.append({"t": s.get("t"), "level": level, "news2_partial": total,
                                "why": ([pattern] if pattern else []) + reasons
                                or [f"partial NEWS2 score {total} ({', '.join(f'{k} {v}' for k, v in sub.items() if v)})"]})
        self.level = level
        row = dict(s, level=level, news2_partial=total,
                   hr_base=b["hr"].mu if b["hr"].ready else None, spo2_base=b["spo2"].mu if b["spo2"].ready else None)
        self.history.append(row)
        return row


# ---------------- demo playback (if the wearable is not connected) ----------------
SCENARIOS = {
    "Stable after PAIR": "stable",
    "Allergic reaction after PAIR (anaphylaxis pattern)": "anaphylaxis",
    "Fever after procedure (infection / cholangitis)": "fever",
    "Fall at home": "fall",
}


def simulate(scenario="stable", n=120, step_s=5, seed=7):
    rng = random.Random(seed)
    hr0, sp0, t0 = rng.uniform(72, 82), rng.uniform(97, 99), rng.uniform(33.6, 34.4)
    t = datetime.now() - timedelta(seconds=n * step_s)
    onset = int(n * 0.55)
    for i in range(n):
        k = max(0, i - onset) / max(1, n - onset)
        hr, sp, ts, gsr, fall = hr0, sp0, t0, 300.0, False
        if scenario == "anaphylaxis" and i >= onset:
            hr, sp, gsr = hr0 + 60 * min(1, 1.6 * k), sp0 - 9 * min(1, 1.4 * k), 300 + 250 * min(1, 2 * k)
        elif scenario == "fever" and i >= onset:
            ts, hr = t0 + 1.8 * min(1, 1.3 * k), hr0 + 22 * min(1, 1.3 * k)
        elif scenario == "fall" and i == onset:
            fall = True
        yield {"t": (t + timedelta(seconds=i * step_s)).strftime("%H:%M:%S"),
               "hr": round(hr + rng.gauss(0, 2.2), 1), "spo2": round(min(100, sp + rng.gauss(0, 0.6)), 1),
               "skin_temp": round(ts + rng.gauss(0, 0.08), 2), "gsr": round(gsr + rng.gauss(0, 12), 0),
               "fall": fall, "sos": False, "lat": 17.4239, "lon": 78.4738, "batt": 87, "src": "demo"}


# ---------------- live link: MQTT ----------------
class MqttBridge:
    """Thin MQTT client for the Streamlit app. Works with the public HiveMQ broker (cloud demo) or a
    Mosquitto broker on the Raspberry Pi clinic box (set ECHINOAI_MQTT_HOST)."""
    def __init__(self, host=BROKER, port=PORT):
        self.host, self.port = host, port
        self.inbox = queue.Queue(maxsize=5000)
        self.client = None
        self.error = None
        self.subscribed = set()
        self._lock = threading.Lock()

    def connect(self, timeout=4.0):
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            self.error = "paho-mqtt is not installed"
            return False
        try:
            c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="echinoai-app-" + secrets.token_hex(3))
            c.on_message = self._on_message
            c.connect(self.host, self.port, keepalive=30)
            c.loop_start()
            t_end = time.time() + timeout
            while not c.is_connected() and time.time() < t_end:
                time.sleep(0.1)
            if not c.is_connected():
                self.error = f"could not reach {self.host}:{self.port}"
                c.loop_stop()
                return False
            self.client = c
            return True
        except Exception as e:                       # network blocked, DNS, etc.
            self.error = f"{type(e).__name__}: {e}"
            return False

    def _on_message(self, client, userdata, msg):
        try:
            data = json.loads(msg.payload.decode())
            data["_topic"] = msg.topic
            self.inbox.put_nowait(data)
        except (ValueError, queue.Full):
            pass

    def watch(self, patient):
        if not self.client:
            return False
        for kind in ("vitals", "alert"):
            topic = TOPIC.format(patient=patient, kind=kind)
            if topic not in self.subscribed:
                self.client.subscribe(topic, qos=0)
                self.subscribed.add(topic)
        return True

    def send_profile(self, patient, profile):
        if not self.client:
            return False
        payload = json.dumps(device_payload(profile, patient), separators=(",", ":"))
        self.client.publish(TOPIC.format(patient=patient, kind="profile"), payload, qos=1, retain=True)
        return True

    def drain(self, patient):
        out = []
        while True:
            try:
                m = self.inbox.get_nowait()
            except queue.Empty:
                break
            if f"/{patient}/" in m.get("_topic", ""):
                out.append(m)
        return out
