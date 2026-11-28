/*
  VEYRA x EchinoAI  -  Stage 2 wearable firmware (ESP32-S3)
  ==========================================================
  Round 1 VEYRA firmware (Team Tech Forge: tested sensors, pins, OLED, SD, GPS, A7670C) + the EchinoAI link:

   1. Joins Wi-Fi and the Raspberry Pi's MQTT broker (Mosquitto). Sensors keep working if Wi-Fi drops.
   2. Pairs itself: listens on  echinoai/v1/assign  and takes the newest patient started in EchinoAI
      (or set FIXED_PATIENT below). Shows the code on the OLED, never a name.
   3. Reads the monitoring profile EchinoAI chose for that patient (what to watch, thresholds, how often).
   4. Pulse + SpO2 from the MAX30102 (Maxim algorithm, 25 samples/s), skin temperature (TMP117),
      falls (MPU6500), sweating (GSR), ECG leads (AD8232), environment (BME688), GPS.
   5. Learns THIS patient's normal (baseline only from normal readings) and raises GREEN / AMBER / RED locally,
      so it still alarms offline. The Pi does the same check again with more history.
   6. Publishes  echinoai/v1/<code>/vitals  every profile interval, and  .../alert  on SOS, fall or RED.
   7. RED or SOS: buzzer + LED + SMS with GPS link through the A7670C (works without Wi-Fi). Logs to microSD.

  Board: ESP32-S3, Arduino core 3.x (uses ledcAttach / ledcWriteTone).
  Libraries (Library Manager): Adafruit SSD1306 + GFX, Adafruit TMP117, Adafruit BME680, SparkFun MAX3010x,
  TinyGPSPlus, PubSubClient (Nick O'Leary), ArduinoJson 7.
  Hobby sensors, not a medical device. Thresholds are prototype values, not clinical ones.
*/
#include <Wire.h>
#include <SPI.h>
#include <SD.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Adafruit_TMP117.h>
#include <Adafruit_BME680.h>
#include <MAX30105.h>
#include "spo2_algorithm.h"
#include <TinyGPSPlus.h>

// ================= SETTINGS: CHANGE THESE =================
const char* WIFI_SSID   = "EchinoAI";          // the Pi's Wi-Fi / your phone hotspot
const char* WIFI_PASS   = "CHANGE-ME";
const char* MQTT_HOST   = "192.168.1.50";      // the Pi's IP (pi_setup.sh prints it)
const int   MQTT_PORT   = 1883;
const char* FIXED_PATIENT = "";                // leave "" to pair automatically, or e.g. "EA-7K2QM"
const char* ALERT_PHONE = "";                  // e.g. "+91XXXXXXXXXX" for SMS on RED / SOS; "" = no SMS
const char* DEVICE_ID   = "VEYRA-01";

// ================= PIN CONFIGURATION (Round 1 board) =================
#define SDA_PIN 8
#define SCL_PIN 9
#define GSR_PIN 1
#define ECG_PIN 4
#define LO_PLUS 5
#define LO_MINUS 6
#define LED_PIN 39
#define BUZZER_PIN 38
#define BUTTON_PIN 40
#define GPS_RX 15
#define GPS_TX 16
#define LTE_RX 17
#define LTE_TX 18
#define SD_CS 10
#define SD_SCK 12
#define SD_MOSI 11
#define SD_MISO 13

// ================= OBJECTS =================
Adafruit_SSD1306 display(128, 64, &Wire, -1);
Adafruit_TMP117 tmp117;
Adafruit_BME680 bme;
MAX30105 particleSensor;
HardwareSerial gpsSerial(1);
HardwareSerial modem(2);
TinyGPSPlus gps;
SPIClass sdSPI(FSPI);
WiFiClient net;
PubSubClient mqtt(net);

bool oledOK = false, tmpOK = false, bmeOK = false, maxOK = false, mpuOK = false, sdOK = false;

// ================= PROFILE (from EchinoAI) =================
struct Profile {
  String code = "";            // patient code, e.g. EA-7K2QM
  String prof = "waiting";     // rupture_watch / lung_cyst / post_procedure / albendazole_home ...
  String risk = "-";
  String stage = "-";
  int    sample_s = 5;
  float  spo2_low = 92, spo2_drop = 4, hr_high = 120, hr_rise_pct = 30, hr_low = 45, temp_rise = 1.0;
  int    sustain = 3;
} P;

// ================= LIVE VALUES =================
float hr = NAN, spo2 = NAN, skinTemp = NAN;
float bmeTemp = NAN, humidity = NAN, pressure = NAN, gasK = NAN;
int   gsrValue = 0, ecgValue = 0;
bool  leadsOff = true, fingerOn = false;
float ax = 0, ay = 0, az = 0, gx = 0, gy = 0, gz = 0;
volatile bool fallFlag = false, sosFlag = false;
String level = "GREEN";
int   alarmStreak = 0;
String lastWhy = "";

// ================= BASELINE (this patient's normal) =================
struct Baseline {
  float mu = 0, var = 1; int n = 0;
  bool ready() const { return n >= 12; }
  float sd() const { return sqrtf(var > 1e-6f ? var : 1e-6f); }
  float z(float x) const { return ready() ? (x - mu) / sd() : 0; }
  void update(float x) {
    float a = n < 12 ? 1.0f / (n + 1) : 0.02f;
    float d = x - mu; mu += a * d; var = (1 - a) * (var + a * d * d); n++;
  }
  void reset() { mu = 0; var = 1; n = 0; }
} bHR, bSpO2, bTemp;

// ================= MPU6500 (Round 1 code) =================
#define MPU_ADDR 0x68
void writeMPU(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(MPU_ADDR); Wire.write(reg); Wire.write(value); Wire.endTransmission();
}
bool readMPU(uint8_t reg, uint8_t* data, uint8_t len) {
  Wire.beginTransmission(MPU_ADDR); Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((uint8_t)MPU_ADDR, len) != len) return false;
  for (int i = 0; i < len; i++) data[i] = Wire.read();
  return true;
}
int16_t read16(uint8_t* d, int i) { return (int16_t)((d[i] << 8) | d[i + 1]); }
void initMPU() {
  uint8_t id = 0;
  if (!readMPU(0x75, &id, 1)) return;
  if (id != 0x70 && id != 0x68 && id != 0x71) return;
  writeMPU(0x6B, 0x01); delay(100);
  writeMPU(0x1A, 0x03); writeMPU(0x19, 0x09); writeMPU(0x1B, 0x08); writeMPU(0x1C, 0x10);   // ±8 g, ±500 °/s
  mpuOK = true;
}
void readMPUData() {
  uint8_t d[14];
  if (!readMPU(0x3B, d, 14)) return;
  ax = read16(d, 0) / 4096.0 * 9.80665; ay = read16(d, 2) / 4096.0 * 9.80665; az = read16(d, 4) / 4096.0 * 9.80665;
  const float R = 0.01745329252;
  gx = read16(d, 8) / 65.5 * R; gy = read16(d, 10) / 65.5 * R; gz = read16(d, 12) / 65.5 * R;
}
// Fall = a hard impact (> 2.5 g) followed within 2 s by lying still (|a| close to 1 g, little rotation)
void checkFall() {
  static unsigned long impactAt = 0;
  float g = sqrtf(ax * ax + ay * ay + az * az) / 9.80665f;
  float rot = fabsf(gx) + fabsf(gy) + fabsf(gz);
  if (g > 2.5f) impactAt = millis();
  if (impactAt && millis() - impactAt > 1000 && millis() - impactAt < 2500 && fabsf(g - 1.0f) < 0.25f && rot < 0.6f) {
    fallFlag = true; impactAt = 0;
  }
  if (impactAt && millis() - impactAt >= 2500) impactAt = 0;
}

// ================= MAX30102: pulse + SpO2 (Maxim algorithm, 100-sample window at 25 Hz) =================
const int32_t BUF = 100;
uint32_t irBuf[BUF], redBuf[BUF];
int32_t bufCount = 0, newSamples = 0;
float hrHist[4] = {0}; int hrIdx = 0, hrN = 0;
void readMAX30102() {
  if (!maxOK) return;
  particleSensor.check();
  while (particleSensor.available()) {
    uint32_t red = particleSensor.getFIFORed(), ir = particleSensor.getFIFOIR();
    particleSensor.nextSample();
    if (bufCount < BUF) { redBuf[bufCount] = red; irBuf[bufCount] = ir; bufCount++; }
    else {                                       // slide the window by one sample
      memmove(redBuf, redBuf + 1, (BUF - 1) * sizeof(uint32_t)); memmove(irBuf, irBuf + 1, (BUF - 1) * sizeof(uint32_t));
      redBuf[BUF - 1] = red; irBuf[BUF - 1] = ir;
    }
    newSamples++;
    fingerOn = ir > 50000;
  }
  if (!fingerOn) { hr = NAN; spo2 = NAN; hrN = 0; return; }
  if (bufCount == BUF && newSamples >= 25) {     // recompute once a second
    newSamples = 0;
    int32_t s, h; int8_t sValid, hValid;
    maxim_heart_rate_and_oxygen_saturation(irBuf, BUF, redBuf, &s, &sValid, &h, &hValid);
    if (hValid && h > 30 && h < 220) {
      hrHist[hrIdx] = h; hrIdx = (hrIdx + 1) % 4; if (hrN < 4) hrN++;
      float t = 0; for (int i = 0; i < hrN; i++) t += hrHist[i]; hr = t / hrN;
    }
    if (sValid && s > 70 && s <= 100) spo2 = s;
  }
}

// ================= OTHER SENSORS =================
void readSlowSensors() {
  gsrValue = analogRead(GSR_PIN);
  ecgValue = analogRead(ECG_PIN);
  leadsOff = digitalRead(LO_PLUS) || digitalRead(LO_MINUS);
  if (tmpOK) { sensors_event_t e; tmp117.getEvent(&e); skinTemp = e.temperature; }
  if (bmeOK && bme.performReading()) {
    bmeTemp = bme.temperature; humidity = bme.humidity; pressure = bme.pressure / 100.0; gasK = bme.gas_resistance / 1000.0;
  }
}
void readGPS() { while (gpsSerial.available()) gps.encode(gpsSerial.read()); }

// ================= A7670C: SMS =================
void readLTE() { while (modem.available()) Serial.write(modem.read()); }
void sendSMS(const String& text) {
  if (strlen(ALERT_PHONE) == 0) return;
  modem.println("AT+CMGF=1"); delay(300);
  modem.print("AT+CMGS=\""); modem.print(ALERT_PHONE); modem.println("\""); delay(300);
  modem.print(text); modem.write(26); delay(500);              // Ctrl+Z sends
}
String mapsLink() {
  if (!gps.location.isValid()) return "GPS: no fix";
  return "https://maps.google.com/?q=" + String(gps.location.lat(), 6) + "," + String(gps.location.lng(), 6);
}

// ================= LOCAL CHECK (mirrors echostage/monitor.py) =================
void evaluate() {
  String why = "";
  bool alarming = false;
  if (!isnan(spo2) && spo2 < P.spo2_low) { why += "SpO2 " + String(spo2, 0) + "% low; "; alarming = true; }
  if (!isnan(spo2) && bSpO2.ready() && bSpO2.mu - spo2 >= P.spo2_drop) { why += "SpO2 down from normal; "; alarming = true; }
  if (!isnan(hr) && hr > P.hr_high) { why += "pulse " + String(hr, 0) + " high; "; alarming = true; }
  if (!isnan(hr) && hr < P.hr_low) { why += "pulse " + String(hr, 0) + " low; "; alarming = true; }
  if (!isnan(hr) && bHR.ready() && hr > bHR.mu * (1 + P.hr_rise_pct / 100.0)) { why += "pulse up from normal; "; alarming = true; }
  if (!isnan(skinTemp) && bTemp.ready() && skinTemp - bTemp.mu >= P.temp_rise) { why += "skin temp up; "; alarming = true; }
  bool pattern = !isnan(hr) && !isnan(spo2) && bHR.ready() && bSpO2.ready()
                 && bHR.z(hr) > 2 && hr >= bHR.mu * 1.2 && bSpO2.z(spo2) < -2 && bSpO2.mu - spo2 >= 3;
  if (pattern) why = "PULSE UP + O2 DOWN (allergic reaction?); " + why;

  alarmStreak = alarming ? alarmStreak + 1 : 0;
  bool sustained = alarmStreak >= P.sustain;
  String prev = level;
  if (sosFlag || fallFlag || (sustained && pattern)) level = "RED";
  else if (sustained) level = "AMBER";
  else level = "GREEN";
  if (sosFlag) why = "SOS button; " + why;
  if (fallFlag) why = "fall detected; " + why;
  lastWhy = why;

  if (!alarming) {                                // learn only from normal readings, refuse slow drift
    if (!isnan(hr) && fabsf(bHR.z(hr)) < 2.5f) bHR.update(hr);
    if (!isnan(spo2) && fabsf(bSpO2.z(spo2)) < 2.5f) bSpO2.update(spo2);
    if (!isnan(skinTemp) && skinTemp > 25 && fabsf(bTemp.z(skinTemp)) < 2.5f) bTemp.update(skinTemp);
  }

  static unsigned long lastSMS = 0;
  if (level == "RED" && (prev != "RED" || sosFlag) && (lastSMS == 0 || millis() - lastSMS > 600000UL)) {
    lastSMS = millis();
    sendSMS("EchinoAI/VEYRA ALERT " + P.code + " (" + P.prof + "): " + why + mapsLink());
  }
}

// ================= MQTT =================
String topic(const char* kind) { return "echinoai/v1/" + P.code + "/" + kind; }

void applyProfile(JsonDocument& d) {
  String code = d["p"] | "";
  if (code.length() == 0) return;
  if (strlen(FIXED_PATIENT) && code != FIXED_PATIENT) return;
  if (code != P.code) {                           // new patient: new baseline
    if (P.code.length()) mqtt.unsubscribe(topic("profile").c_str());
    bHR.reset(); bSpO2.reset(); bTemp.reset(); alarmStreak = 0;
    P.code = code;
    mqtt.subscribe(topic("profile").c_str(), 1);
  }
  P.prof = d["prof"] | "monitor"; P.risk = d["risk"] | "-"; P.stage = d["st"] | "-";
  P.sample_s = max(1, (int)(d["s"] | 5));
  JsonObject th = d["th"];
  P.spo2_low = th["spo2"] | 92.0; P.spo2_drop = th["dspo2"] | 4.0; P.hr_high = th["hr"] | 120.0;
  P.hr_rise_pct = th["dhr"] | 30.0; P.hr_low = th["hrl"] | 45.0; P.temp_rise = th["dt"] | 1.0; P.sustain = th["n"] | 3;
  Serial.printf("Profile: %s %s %s risk %s every %d s\n", P.code.c_str(), P.prof.c_str(), P.stage.c_str(), P.risk.c_str(), P.sample_s);
}

void onMessage(char* t, byte* payload, unsigned int len) {
  JsonDocument d;
  if (deserializeJson(d, payload, len)) return;
  applyProfile(d);
}

void keepConnected() {
  static unsigned long lastTry = 0;
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - lastTry > 10000) { lastTry = millis(); WiFi.disconnect(); WiFi.begin(WIFI_SSID, WIFI_PASS); }
    return;
  }
  if (!mqtt.connected() && millis() - lastTry > 5000) {
    lastTry = millis();
    String id = String(DEVICE_ID) + "-" + String((uint32_t)ESP.getEfuseMac(), HEX);
    if (mqtt.connect(id.c_str())) {
      mqtt.subscribe("echinoai/v1/assign", 1);
      if (strlen(FIXED_PATIENT)) { P.code = FIXED_PATIENT; }
      if (P.code.length()) mqtt.subscribe(topic("profile").c_str(), 1);
    }
  }
}

void addNum(JsonDocument& d, const char* k, float v, int dec = 1) {
  if (isnan(v)) d[k] = nullptr; else d[k] = roundf(v * powf(10, dec)) / powf(10, dec);
}

void publishVitals() {
  if (!mqtt.connected() || P.code.length() == 0) return;
  JsonDocument d;
  addNum(d, "hr", hr); addNum(d, "spo2", spo2); addNum(d, "skin_temp", skinTemp, 2);
  d["gsr"] = gsrValue; d["ecg_leads"] = leadsOff ? "off" : "on"; d["finger"] = fingerOn;
  d["fall"] = (bool)fallFlag; d["sos"] = (bool)sosFlag;
  if (gps.location.isValid()) { d["lat"] = gps.location.lat(); d["lon"] = gps.location.lng(); }
  addNum(d, "env_t", bmeTemp); addNum(d, "hum", humidity, 0);
  d["level"] = level; d["src"] = "veyra"; d["dev"] = DEVICE_ID;
  char buf[384]; size_t n = serializeJson(d, buf, sizeof(buf));
  mqtt.publish(topic("vitals").c_str(), (const uint8_t*)buf, n, false);
  if (sosFlag || fallFlag || level == "RED") {
    JsonDocument a; a["level"] = level; a["why"] = lastWhy; a["fall"] = (bool)fallFlag; a["sos"] = (bool)sosFlag;
    if (gps.location.isValid()) { a["lat"] = gps.location.lat(); a["lon"] = gps.location.lng(); }
    n = serializeJson(a, buf, sizeof(buf));
    mqtt.publish(topic("alert").c_str(), (const uint8_t*)buf, n, false);
  }
}

// ================= SD LOG =================
void logToSD() {
  if (!sdOK) return;
  File f = SD.open("/veyra_log.csv", FILE_APPEND);
  if (!f) return;
  f.printf("%lu,%s,%.1f,%.1f,%.2f,%d,%d,%.2f,%s\n", millis(), P.code.c_str(), hr, spo2, skinTemp, gsrValue, ecgValue, az, level.c_str());
  f.close();
}

// ================= LED, BUZZER, SOS BUTTON =================
void updateOutputs() {
  static unsigned long pressedAt = 0;
  bool pressed = digitalRead(BUTTON_PIN) == LOW;
  if (pressed && !pressedAt) pressedAt = millis();
  if (!pressed) pressedAt = 0;
  if (pressedAt && millis() - pressedAt > 1500) { sosFlag = true; pressedAt = 0; }   // hold 1.5 s = SOS

  unsigned long t = millis();
  if (level == "RED") {                           // fast beeping
    bool on = (t / 250) % 2;
    digitalWrite(LED_PIN, on); ledcWriteTone(BUZZER_PIN, on ? 2600 : 0);
  } else if (level == "AMBER") {                  // short chirp every 3 s
    bool on = (t % 3000) < 120;
    digitalWrite(LED_PIN, (t / 500) % 2); ledcWriteTone(BUZZER_PIN, on ? 2000 : 0);
  } else {                                        // heartbeat blink, silent
    digitalWrite(LED_PIN, (t % 2000) < 150); ledcWriteTone(BUZZER_PIN, 0);
  }
}

// ================= OLED =================
void drawScreen() {
  static byte page = 0;
  static unsigned long last = 0;
  if (!oledOK || millis() - last < 2000) return;
  last = millis();
  display.clearDisplay(); display.setTextColor(SSD1306_WHITE); display.setCursor(0, 0);
  if (level != "GREEN") page = 0; else page = (page + 1) % 3;
  if (page == 0) {
    display.setTextSize(1); display.println(P.code.length() ? "VEYRA x EchinoAI" : "VEYRA - waiting");
    display.setTextSize(2); display.println(P.code.length() ? P.code : String("no patient"));
    display.setTextSize(1); display.printf("%s %s\n", P.stage.c_str(), P.prof.c_str());
    display.setTextSize(2); display.println(level);
  } else if (page == 1) {
    display.setTextSize(1); display.println("VITALS");
    display.setTextSize(2);
    if (fingerOn && !isnan(hr)) display.printf("%3.0f bpm\n", hr); else display.println("-- bpm");
    if (fingerOn && !isnan(spo2)) display.printf("%3.0f %%O2\n", spo2); else display.println("-- %O2");
    display.setTextSize(1); display.printf("Skin %.1f C  GSR %d\n", skinTemp, gsrValue);
  } else {
    display.setTextSize(1); display.println("LINKS");
    display.printf("WiFi %s\n", WiFi.status() == WL_CONNECTED ? "ok" : "--");
    display.printf("Pi   %s\n", mqtt.connected() ? "ok" : "--");
    display.printf("GPS  %d sats\n", gps.satellites.isValid() ? (int)gps.satellites.value() : 0);
    display.printf("SD   %s  ECG %s\n", sdOK ? "ok" : "--", leadsOff ? "off" : "on");
    display.printf("Env  %.1fC %.0f%%\n", bmeTemp, humidity);
  }
  display.display();
}

// ================= SETUP =================
void setup() {
  Serial.begin(115200);
  delay(800);
  Serial.println("\nVEYRA x EchinoAI starting");
  pinMode(LED_PIN, OUTPUT); pinMode(BUTTON_PIN, INPUT_PULLUP); pinMode(LO_PLUS, INPUT); pinMode(LO_MINUS, INPUT);
  ledcAttach(BUZZER_PIN, 2000, 8);
  analogReadResolution(12);

  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.setClock(100000);
  oledOK = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  if (oledOK) { display.clearDisplay(); display.setTextColor(SSD1306_WHITE); display.setCursor(0, 0); display.println("VEYRA x EchinoAI"); display.println("starting..."); display.display(); }

  tmpOK = tmp117.begin(0x48, &Wire);
  bmeOK = bme.begin(0x77, true) || bme.begin(0x76, true);
  if (bmeOK) {
    bme.setTemperatureOversampling(BME680_OS_8X); bme.setHumidityOversampling(BME680_OS_2X);
    bme.setPressureOversampling(BME680_OS_4X); bme.setIIRFilterSize(BME680_FILTER_SIZE_3); bme.setGasHeater(320, 150);
  }
  maxOK = particleSensor.begin(Wire, I2C_SPEED_FAST);
  if (maxOK) particleSensor.setup(60, 4, 2, 100, 411, 4096);   // brightness, avg 4, red+IR, 100 sps -> 25 Hz, 411 us, 4096 nA
  initMPU();

  gpsSerial.begin(9600, SERIAL_8N1, GPS_RX, GPS_TX);
  modem.begin(115200, SERIAL_8N1, LTE_RX, LTE_TX);
  sdSPI.begin(SD_SCK, SD_MISO, SD_MOSI, SD_CS);
  sdOK = SD.begin(SD_CS, sdSPI, 10000000);

  Serial.printf("OLED %d TMP117 %d BME688 %d MAX30102 %d MPU6500 %d SD %d\n", oledOK, tmpOK, bmeOK, maxOK, mpuOK, sdOK);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMessage);
  mqtt.setBufferSize(1024);
  if (strlen(FIXED_PATIENT)) P.code = FIXED_PATIENT;
  modem.println("AT");
}

// ================= LOOP =================
void loop() {
  readGPS();
  readMAX30102();
  readLTE();
  if (mpuOK) { readMPUData(); checkFall(); }
  updateOutputs();
  keepConnected();
  mqtt.loop();

  static unsigned long lastSlow = 0, lastSample = 0, lastLog = 0;
  if (millis() - lastSlow >= 500) { lastSlow = millis(); readSlowSensors(); }
  if (millis() - lastSample >= (unsigned long)P.sample_s * 1000UL) {
    lastSample = millis();
    evaluate();
    publishVitals();
    fallFlag = false; sosFlag = false;          // sent once
    Serial.printf("%s %s hr %.0f spo2 %.0f skin %.2f gsr %d %s\n", P.code.c_str(), level.c_str(), hr, spo2, skinTemp, gsrValue, lastWhy.c_str());
  }
  if (millis() - lastLog >= 5000) { lastLog = millis(); logToSD(); }
  drawScreen();
}
