/*
  VEYRA x EchinoAI  -  Stage 2 continuous monitor (ESP32-S3)
  -----------------------------------------------------------
  Round 1 VEYRA wearable, re-used as the bedside / home monitor for patients EchinoAI flags as high risk.

  1. Subscribes  echinoai/v1/<PATIENT>/profile  (retained JSON sent by the EchinoAI app: what to watch, thresholds)
  2. Reads MAX30102 (pulse + SpO2), MLX90614 (skin temp), MPU6050 (fall), GSR, SOS button
  3. Learns THIS patient's normal (EWMA baseline, only from normal readings) and checks the profile thresholds
  4. Publishes echinoai/v1/<PATIENT>/vitals every profile.s seconds, and .../alert on AMBER/RED
  5. On RED: buzzer + vibration + SMS through the A7670C 4G module (works even if Wi-Fi drops)
  6. OLED shows patient code, profile, stage, live vitals and alert level

  STATUS: template written for the hackathon, NOT yet compiled on our board. Merge with the Round 1 firmware
  (keep its tested sensor + 4G code, add the MQTT/profile/baseline parts from here). Pins below are placeholders.
  Hobby sensors, not a medical device; prototype thresholds.

  Libraries (Arduino Library Manager): PubSubClient (Nick O'Leary), ArduinoJson 7, SparkFun MAX3010x,
  Adafruit MLX90614, Adafruit MPU6050, Adafruit SSD1306 + GFX.
*/
#include <WiFi.h>
#include <Wire.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include "MAX30105.h"
#include "spo2_algorithm.h"
#include <Adafruit_MLX90614.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_SSD1306.h>

// ---------- settings: CHANGE THESE ----------
const char* WIFI_SSID   = "YOUR_HOTSPOT";
const char* WIFI_PASS   = "YOUR_PASSWORD";
const char* MQTT_HOST   = "broker.hivemq.com";   // or the Raspberry Pi clinic box IP (Mosquitto)
const int   MQTT_PORT   = 1883;
String      PATIENT     = "EA-XXXXX";            // code shown in the EchinoAI Monitoring tab (never a name)
const char* DOCTOR_SMS  = "+91XXXXXXXXXX";

// ---------- pins: match the Round 1 board ----------
#define I2C_SDA 8
#define I2C_SCL 9
#define PIN_GSR 4
#define PIN_BUZZ 5
#define PIN_VIB 7
#define PIN_SOS 6
#define MODEM_RX 17
#define MODEM_TX 18

WiFiClient net;
PubSubClient mqtt(net);
MAX30105 pox;
Adafruit_MLX90614 mlx;
Adafruit_MPU6050 mpu;
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
HardwareSerial modem(1);

// ---------- profile (defaults until EchinoAI sends one) ----------
struct Profile {
  String prof = "waiting";  String risk = "-";  String stage = "-";
  int sample_s = 5;  float spo2_low = 92, spo2_drop = 4, hr_high = 120, hr_rise = 30, hr_low = 45, dt = 1.0;  int sustain = 3;
} P;

// ---------- per-patient learned baseline ----------
struct Base { float mu = 0, var = 1; int n = 0;
  bool ready() const { return n >= 12; }
  float z(float x) const { return ready() ? (x - mu) / sqrt(max(var, 1e-6f)) : 0; }
  void update(float x) { float a = n < 12 ? 1.0f / (n + 1) : 0.02f; float d = x - mu; mu += a * d; var = (1 - a) * (var + a * d * d); n++; }
} bHR, bSPO2, bT;

uint32_t irBuf[100], redBuf[100];
float hr = NAN, spo2 = NAN, tskin = NAN, gsr = 0;  bool fallFlag = false, sosFlag = false;
int streak = 0;  String level = "GREEN";  unsigned long lastPub = 0;  bool smsSent = false;

void onMessage(char* topic, byte* payload, unsigned int len) {
  JsonDocument d;
  if (deserializeJson(d, payload, len)) return;
  P.prof = d["prof"] | "?";  P.risk = d["risk"] | "?";  P.stage = d["st"] | "?";  P.sample_s = d["s"] | 5;
  JsonObject th = d["th"];
  P.spo2_low = th["spo2"] | 92;  P.spo2_drop = th["dspo2"] | 4;  P.hr_high = th["hr"] | 120;
  P.hr_rise = th["dhr"] | 30;  P.hr_low = th["hrl"] | 45;  P.dt = th["dt"] | 1.0;  P.sustain = th["n"] | 3;
  smsSent = false;
}

void connectAll() {
  if (WiFi.status() != WL_CONNECTED) { WiFi.begin(WIFI_SSID, WIFI_PASS); for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) delay(250); }
  if (WiFi.status() == WL_CONNECTED && !mqtt.connected()) {
    String id = "veyra-" + PATIENT;
    if (mqtt.connect(id.c_str())) mqtt.subscribe(("echinoai/v1/" + PATIENT + "/profile").c_str(), 1);
  }
}

void sendSMS(const String& text) {             // A7670C AT commands (4G)
  modem.println("AT+CMGF=1"); delay(300);
  modem.print("AT+CMGS=\""); modem.print(DOCTOR_SMS); modem.println("\""); delay(300);
  modem.print(text); modem.write(26); delay(2000);
}

void readSensors() {
  for (int i = 0; i < 100; i++) { while (!pox.available()) pox.check(); redBuf[i] = pox.getRed(); irBuf[i] = pox.getIR(); pox.nextSample(); }
  int32_t s, h; int8_t vs, vh;
  maxim_heart_rate_and_oxygen_saturation(irBuf, 100, redBuf, &s, &vs, &h, &vh);
  hr = vh ? h : NAN;  spo2 = vs ? s : NAN;
  tskin = mlx.readObjectTempC();
  gsr = analogRead(PIN_GSR);
  sensors_event_t a, g, t; mpu.getEvent(&a, &g, &t);
  float amag = sqrt(a.acceleration.x * a.acceleration.x + a.acceleration.y * a.acceleration.y + a.acceleration.z * a.acceleration.z) / 9.81;
  fallFlag = amag > 2.8;                         // crude impact check; Round 1 TinyML fall model is better if available
  sosFlag = digitalRead(PIN_SOS) == LOW;
}

String why = "";
void evaluate() {
  why = "";  bool alarm = false, pattern = false;
  if (!isnan(spo2) && spo2 < P.spo2_low) { alarm = true; why += "SpO2 low; "; }
  if (!isnan(spo2) && bSPO2.ready() && bSPO2.mu - spo2 >= P.spo2_drop) { alarm = true; why += "SpO2 drop; "; }
  if (!isnan(hr) && (hr > P.hr_high || hr < P.hr_low)) { alarm = true; why += "pulse; "; }
  if (!isnan(hr) && bHR.ready() && hr > bHR.mu * (1 + P.hr_rise / 100)) { alarm = true; why += "pulse rise; "; }
  if (!isnan(tskin) && bT.ready() && tskin - bT.mu >= P.dt) { alarm = true; why += "temp rise; "; }
  if (!isnan(hr) && !isnan(spo2) && bHR.ready() && bSPO2.ready() && bHR.z(hr) > 2 && hr >= bHR.mu * 1.2
      && bSPO2.z(spo2) < -2 && bSPO2.mu - spo2 >= 3) { pattern = true; why = "ANAPHYLAXIS PATTERN; " + why; }
  streak = alarm ? streak + 1 : 0;
  if (sosFlag || fallFlag || (streak >= P.sustain && pattern)) level = "RED";
  else if (streak >= P.sustain) level = "AMBER";
  else level = "GREEN";
  if (!alarm) {                                  // learn only from normal readings, refuse slow drift
    if (!isnan(hr) && fabs(bHR.z(hr)) < 2.5) bHR.update(hr);
    if (!isnan(spo2) && fabs(bSPO2.z(spo2)) < 2.5) bSPO2.update(spo2);
    if (!isnan(tskin) && fabs(bT.z(tskin)) < 2.5) bT.update(tskin);
  }
}

void publish() {
  JsonDocument d;
  d["t"] = millis() / 1000;  d["src"] = "veyra";
  if (!isnan(hr)) d["hr"] = hr;  if (!isnan(spo2)) d["spo2"] = spo2;  if (!isnan(tskin)) d["skin_temp"] = tskin;
  d["gsr"] = gsr;  d["fall"] = fallFlag;  d["sos"] = sosFlag;  d["level"] = level;
  char buf[256]; size_t n = serializeJson(d, buf);
  mqtt.publish(("echinoai/v1/" + PATIENT + "/vitals").c_str(), buf, n);
  if (level != "GREEN") {
    JsonDocument a; a["level"] = level; a["why"] = why; a["prof"] = P.prof;
    n = serializeJson(a, buf); mqtt.publish(("echinoai/v1/" + PATIENT + "/alert").c_str(), buf, n);
  }
}

void draw() {
  oled.clearDisplay(); oled.setTextSize(1); oled.setTextColor(SSD1306_WHITE); oled.setCursor(0, 0);
  oled.printf("%s %s\n", PATIENT.c_str(), P.stage.c_str());
  oled.printf("%s (%s)\n", P.prof.c_str(), P.risk.c_str());
  oled.printf("HR %3.0f  SpO2 %3.0f\n", isnan(hr) ? 0 : hr, isnan(spo2) ? 0 : spo2);
  oled.printf("Skin %4.1fC base %s\n", isnan(tskin) ? 0 : tskin, bHR.ready() ? "ok" : "learning");
  oled.setTextSize(2); oled.setCursor(0, 44); oled.print(level); oled.display();
}

void setup() {
  Serial.begin(115200);
  Wire.begin(I2C_SDA, I2C_SCL);
  pinMode(PIN_BUZZ, OUTPUT); pinMode(PIN_VIB, OUTPUT); pinMode(PIN_SOS, INPUT_PULLUP);
  modem.begin(115200, SERIAL_8N1, MODEM_RX, MODEM_TX);
  oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  if (!pox.begin(Wire, I2C_SPEED_FAST)) Serial.println("MAX30102 not found");
  pox.setup(60, 4, 2, 100, 411, 4096);
  mlx.begin(); mpu.begin();
  mqtt.setServer(MQTT_HOST, MQTT_PORT); mqtt.setBufferSize(512); mqtt.setCallback(onMessage);
  connectAll();
}

void loop() {
  connectAll(); mqtt.loop();
  readSensors(); evaluate(); draw();
  bool red = level == "RED";
  digitalWrite(PIN_BUZZ, red); digitalWrite(PIN_VIB, red || level == "AMBER");
  if (red && !smsSent) { sendSMS("EchinoAI/VEYRA ALERT " + PATIENT + " (" + P.stage + ", " + P.prof + "): " + why); smsSent = true; }
  if (!red) smsSent = false;
  if (millis() - lastPub > (unsigned long)P.sample_s * 1000UL && mqtt.connected()) { publish(); lastPub = millis(); }
}
