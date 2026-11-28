# Stage 0 · VEYRA Health (early warning, before any scan)

**Story.** VEYRA is given to people at high risk of hydatid disease: cattle, sheep and goat handlers, slaughterhouse
workers, families with dogs, people in endemic districts. The device learns the wearer's own normal, keeps the
**last 20 readings** and the **20 most abnormal readings** (with dates), takes a short symptom check-in, and says
**"see a doctor"** when warning signs appear. The wearer downloads a **report PDF** from the device's own website and
takes it to the doctor. The doctor uploads the **CT scan + the report PDF** into EchinoAI (website or Android app).
EchinoAI stages the cyst from the scan/report as before; the device report is an extra **decision factor around the
stage**: possible complication (doctor confirms), urgency, "image the lungs". It never changes the WHO stage.

**Honest limits.** A hydatid cyst is usually silent for years and no wearable can see it. Vitals change only with
complications: fever (infected cyst, blocked bile duct), low oxygen + cough (lung cyst, rupture into the airway),
pulse up + oxygen down (allergic reaction when a cyst leaks). The early symptoms (right upper belly pain, a lump,
yellow eyes, long cough) come from the check-in. Skin temperature, not core: fever = a rise of 1 °C or more above the
wearer's own normal. Prototype thresholds, not a medical device.

| Piece | File |
|---|---|
| Rules (score, last 20 / abnormal 20, alert) | `veyra_echinoai/veyra_logic.h` = `echostage/veyra_report.py` (checked identical by `python tools/test_veyra_logic.py`: demo week + 200 random weeks) |
| Website served by the ESP32 | `veyra_site/index.html` → `python tools/build_veyra_site.py` → `veyra_echinoai/veyra_site.h` (8 KB gzipped) |
| Report PDF | made in the phone's browser: 3 pages (summary + alert, last 20, most abnormal 20), data embedded (marker block + attached `veyra_report.json`) + SHA-256 |
| EchinoAI side | `POST /api/device_report`, `device_report_id` in `/api/analyse`, "VEYRA device report" card |
| Demo without hardware | `python tools/mock_veyra_device.py` → http://localhost:8090 (Ravi K, cattle handler, evening fevers + belly pain → "See a doctor") |

**Use it.** Flash the sketch (below). On the phone: join Wi-Fi **VEYRA-01** (password `veyra1234`), open
**http://192.168.4.1** (or http://veyra.local). The OLED shows OK / SEE DOC / URGENT and the address. The phone sets
the device clock if Wi-Fi time (NTP) and GPS have not. One stored reading per `READING_MIN` minutes (60; **set 1 for
the demo** so 20 readings come in 20 minutes). Data survives power-off (LittleFS: pick a partition scheme with SPIFFS).

**Alert rules** (same in C++ and Python):
- **URGENT**: pulse up ≥ 20% and SpO2 down ≥ 3 together; coughing blood or salty fluid; itchy rash + short of breath; yellow eyes + fever.
- **SEE A DOCTOR**: fever in ≥ 3 readings in 7 days; low oxygen in ≥ 3; check-in: right upper belly pain, lump, yellow eyes, cough > 2 weeks, rash; high-risk (≥ 2 risk answers) + any warning sign.
- Otherwise none (high-risk people are told to ask about a screening ultrasound).

# Stage 2 · VEYRA × EchinoAI

**EchinoAI decides who to watch and what to watch for. VEYRA watches.**

VEYRA is our Round 1 wearable (Team Tech Forge). Here it becomes the monitor for patients that EchinoAI flags as
high risk. Everything runs on our own Raspberry Pi: no cloud.

```
report ─► EchinoAI on the Pi (stage + evidence + doctor sign-off)
              │  monitoring profile  ─ MQTT (Mosquitto on the Pi, local Wi-Fi) ─►  VEYRA (ESP32-S3)
              │                                                                     learns the patient's normal,
              ◄──────────────  vitals every profile interval · alerts  ─────────────  OLED, buzzer, SMS over 4G
          website + phone app: live chart, partial NEWS2, alert log
```

## Board (Round 1 pins)

| Part | Connection |
|---|---|
| I2C bus (OLED SSD1306 0x3C, TMP117 0x48, BME688 0x76/0x77, MAX30102, MPU6500 0x68) | SDA 8, SCL 9 |
| Grove GSR | analog 1 |
| AD8232 ECG | analog 4, LO+ 5, LO− 6 |
| LED / passive buzzer / SOS button | 39 / 38 / 40 (button to GND, internal pull-up) |
| GPS (UART1) | RX 15, TX 16, 9600 baud |
| A7670C 4G (UART2) | RX 17, TX 18, 115200 baud |
| microSD (SPI) | CS 10, SCK 12, MOSI 11, MISO 13 |

## Firmware: `veyra_echinoai/veyra_echinoai.ino`

The Round 1 test firmware (all sensors, OLED, SD, GPS, A7670C) merged with the EchinoAI link:

- **Pairing:** listens on `echinoai/v1/assign` and takes the newest patient started on the Pi (or set `FIXED_PATIENT`).
  The OLED shows the patient code (e.g. `EA-7K2QM`), never a name.
- **Pulse + SpO2:** MAX30102 at 25 samples/s with the Maxim algorithm (SparkFun `spo2_algorithm.h`), 4-reading
  average for pulse. No finger (IR < 50 000) = no reading sent, never a made-up value.
- **Skin temperature:** TMP117 (Round 1 uses TMP117, not the MLX90614 in the deck). Fever = rise from the patient's
  own baseline, because skin is cooler than the body core.
- **Fall:** MPU6500 impact > 2.5 g, then lying still within ~2 s.
- **SOS:** hold the button 1.5 s.
- **Local alarm (works offline):** same rules as `echostage/monitor.py`: learned baseline (only from normal
  readings), profile thresholds, RED for an allergic reaction only when pulse is up **and** SpO2 is down together.
  RED = fast beeping + LED + SMS with a Google Maps link (if `ALERT_PHONE` is set), at most one SMS per 10 minutes.
- **Logs** every 5 s to `/veyra_log.csv` on the microSD.
- The buzzer no longer beeps every 2 s like the Round 1 test sketch: silent when GREEN.

### Flash it (Arduino IDE)
1. Boards Manager: **esp32 by Espressif, version 3.x**. Board: *ESP32S3 Dev Module*.
2. Library Manager: Adafruit SSD1306, Adafruit GFX, Adafruit TMP117, Adafruit BME680, SparkFun MAX3010x,
   TinyGPSPlus, PubSubClient (Nick O'Leary), ArduinoJson (v7).
3. At the top of the sketch set `WIFI_SSID`, `WIFI_PASS`, `MQTT_HOST` (the Pi's IP that `pi_setup.sh` prints),
   and optionally `ALERT_PHONE`.
4. Upload, open Serial Monitor at 115200: you should see the sensor status line, then a line every few seconds.
5. In EchinoAI stage a high-risk case (e.g. *Ruptured cyst*) → **Start VEYRA monitoring**. The OLED shows the code
   within a few seconds and the Monitoring page starts to fill.

**Status:** written against the Round 1 sketch and the library APIs, but **not compiled here** (no Arduino
toolchain in our build environment). Compile errors, if any, will be small: paste them to Rayhan.

## Test without the hardware
`python tools/fake_veyra.py --host <Pi IP> --scenario anaphylaxis` speaks exactly the same MQTT protocol. Tested end
to end: H13 (ruptured cyst) → `rupture_watch` profile → paired → 120 readings → RED allergic-reaction alert.

## MQTT topics (Mosquitto on the Pi, port 1883, local network only)

| Topic | Direction | Example |
|---|---|---|
| `echinoai/v1/assign` (retained) | Pi → wearable | newest patient's profile (same JSON as below) |
| `echinoai/v1/<code>/profile` (retained) | Pi → wearable | `{"p":"EA-7F3KQ","prof":"rupture_watch","risk":"HIGH","st":"CE2","s":5,"h":72,"th":{"spo2":92,"dspo2":4,"hr":120,"dhr":30,"hrl":45,"dt":1.0,"n":3},"watch":["spo2","hr","skin_temp","motion"]}` |
| `echinoai/v1/<code>/vitals` | wearable → Pi | `{"hr":78.5,"spo2":98,"skin_temp":34.12,"gsr":310,"ecg_leads":"on","finger":true,"fall":false,"sos":false,"level":"GREEN","src":"veyra"}` |
| `echinoai/v1/<code>/alert` | wearable → Pi | `{"level":"RED","why":"PULSE UP + O2 DOWN (allergic reaction?); ...","fall":false,"sos":false}` |

If MQTT is not possible, the wearable (or anything) can `POST` one vitals JSON to `/api/monitor/<code>/reading`.

**Hobby sensors, not a medical device. Thresholds are prototype values, not clinical ones.**
