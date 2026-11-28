# Stage 2 · VEYRA × EchinoAI

**EchinoAI decides who to watch and what to watch for. VEYRA watches.**

VEYRA is our Round 1 wearable (ESP32-S3, MAX30102, MLX90614, MPU6050, GSR, A7670C 4G, OLED, SOS button). Here it becomes the continuous monitor for patients that EchinoAI flags as high risk.

```
report ─► EchinoAI (Stage 1: stage + evidence + doctor sign-off)
              │  monitoring profile (JSON, MQTT, retained)
              ▼
          VEYRA wearable (Stage 2: learns the patient's normal, watches the right vitals)
              │  vitals every 5 s · alerts · SMS over 4G on RED
              ▼
          EchinoAI Monitoring tab (live chart, partial NEWS2, alert log)
```

## Which patients, which vitals

| EchinoAI finds | Profile | Watches first | How long |
|---|---|---|---|
| Rupture / infection / biliary communication | `rupture_watch` (HIGH) | SpO2, pulse, temperature | 72 h |
| Active lung cyst | `lung_cyst` (HIGH) | SpO2 | 72 h |
| Active cyst going for PAIR / catheter / surgery | `post_procedure` (HIGH) | SpO2 + pulse (anaphylaxis), GSR as support | 48 h |
| Small active cyst on albendazole at home | `albendazole_home` (MEDIUM) | daily skin temperature | 4 weeks |
| CE4 / CE5 / CL | `follow_up_only` (LOW) | no wearable, just a scan reminder | — |

## Alerts
- **Learned baseline per patient**: the wearable learns each patient's normal pulse, SpO2 and skin temperature from their first readings. It keeps learning only while readings are normal, and ignores slow drift, so a fever can't become the new normal.
- **Multi-sensor agreement**: RED for an allergic reaction needs pulse **up** and SpO2 **down** together.
- **Partial NEWS2** (3 of 6 parameters: SpO2, pulse, temperature) is shown in the app.
- Skin temperature (MLX90614) is lower than core temperature, so fever = **rise from the patient's own baseline**, not a fixed 38 °C.
- RED triggers the buzzer, vibration and an SMS to the doctor over 4G (no Wi-Fi needed for the SMS).

## MQTT topics
Broker: `broker.hivemq.com:1883` for the cloud demo, or Mosquitto on the Raspberry Pi clinic box (set `ECHINOAI_MQTT_HOST`).
The public broker is open to anyone, so the patient is only ever a random code like `EA-7F3KQ`, never a name.

| Topic | Direction | Example |
|---|---|---|
| `echinoai/v1/<code>/profile` (retained) | app → wearable | `{"p":"EA-7F3KQ","prof":"post_procedure","risk":"HIGH","st":"CE2","s":5,"h":48,"th":{"spo2":92,"dspo2":4,"hr":120,"dhr":30,"hrl":45,"dt":1.0,"n":3},"watch":["spo2","hr","skin_temp","gsr"]}` |
| `echinoai/v1/<code>/vitals` | wearable → app | `{"t":812,"hr":78,"spo2":98,"skin_temp":34.1,"gsr":310,"fall":false,"sos":false,"level":"GREEN"}` |
| `echinoai/v1/<code>/alert` | wearable → app | `{"level":"RED","why":"ANAPHYLAXIS PATTERN; SpO2 drop; pulse rise;","prof":"post_procedure"}` |

Tested: profile → device (retained) → 20 vitals back to the app over a local broker.

## Firmware
`veyra_echinoai/veyra_echinoai.ino` is a template: MQTT, profile parsing, baseline learning, alert logic, OLED, SMS. It has **not been compiled on our board yet**. Merge it with the Round 1 firmware (keep Round 1's tested sensor and 4G code) and match the pins.

**Hobby sensors, not a medical device. Thresholds are prototype values, not clinical ones.**
