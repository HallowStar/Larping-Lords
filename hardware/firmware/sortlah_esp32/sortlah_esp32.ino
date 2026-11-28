/*
  SortLah - ESP32-S3 firmware (turn + tilt tray)
  ==============================================
  Board: "ESP32S3 Dev Module" (esp32 by Espressif Systems, core 3.x or 4.x). Plug into the port labelled UART.
  Serial: 115200 baud, one command per line (newline). No extra libraries needed.

  Wiring (same as the blueprint):
    SG90 #1 TILT  orange -> GPIO 18   red -> 5V   brown -> GND
    SG90 #2 TURN  orange -> GPIO 17   red -> 5V   brown -> GND
    Avoid IR      OUT    -> GPIO 4    VCC -> 3V3  GND   -> GND
    RGB module (optional) R,G,B -> GPIO 5,6,7, "-" -> GND
    Flame module (optional) DO -> GPIO 15, VCC -> 3V3, GND -> GND   (enable with: CAL FLAME 1)
  If the board restarts when the servos move, power the servos' red wires from a power bank
  and connect the power bank's ground to the ESP32's GND.

  LAPTOP -> ESP32                         ESP32 -> LAPTOP
    PING                                    PONG            (also sent every second as a heartbeat)
    STATUS                                  HAND 0|1, FLAME 0|1 (when enabled), PONG
    SORT D | SORT R | SORT G                DONE SORT D     (turn, tilt into the bin, level)
    PEEL                                    DONE PEEL       (slow tilt toward Deposit, max PEEL_MAX deg)
    STOP                                    DONE STOP       (level now, cancels anything)
    LEVEL                                   DONE LEVEL      (axis A, tray level: the rest pose)
    SHAKE                                   DONE SHAKE      (small wiggle to free a stuck item)
    LED r g b      (0-255 each)             OK
    ANGLE T 90 / ANGLE R 45  (calibration)  DONE ANGLE
    CAL SHOW | CAL <KEY> <value> | CAL RESET   (saved in flash)
                                            READY           (after boot)
                                            HAND 1 / HAND 0 (something in the opening / clear)
                                            LOCKED          (move refused or paused: hand inside)
                                            FLAME 1 / FLAME 0 (only if enabled)
                                            ERR <reason>

  Bins: axis A (rest) = Deposit <-> General, axis B (turned 90 deg) = Recyclables <-> General.
  Tilting toward the FRONT bins (Deposit, Recyclables) uses FRONT_SIGN; General is the other way,
  so General can be reached from either axis without turning.
*/

#include <Preferences.h>

#if !defined(ESP_ARDUINO_VERSION_MAJOR) || ESP_ARDUINO_VERSION_MAJOR < 3
#error "Install 'esp32 by Espressif Systems' version 3.x or newer in the Boards Manager"
#endif

// ---------------- pins ----------------
const int PIN_TILT = 18, PIN_TURN = 17, PIN_HAND = 4, PIN_FLAME = 15;
const int PIN_R = 5, PIN_G = 6, PIN_B = 7;
const int SERVO_HZ = 50, SERVO_BITS = 14;

// ---------------- settings (change with CAL, saved in flash) ----------------
struct Config {
  int tiltLevel = 90;    // tilt servo angle when the tray is level
  int tiltAmount = 50;   // how far to tilt for a sort (degrees)
  int frontSign = -1;    // -1 or +1: which tilt direction drops into the FRONT bins
  int turnA = 45;        // turn servo angle for axis A (Deposit <-> General)
  int turnB = 135;       // turn servo angle for axis B (Recyclables <-> General)
  int peelMax = 20;      // peel-off stops tilting at this many degrees
  int peelStepMs = 40;   // ms per 1-degree peel step
  int dwellMs = 400;     // pause at full tilt so items slide off
  int speedMs = 12;      // ms per 1-degree step for normal moves (lower = faster)
  int handActiveLow = 1; // Avoid module pulls OUT low when it sees something
  int flame = 0;         // 1 = flame sensor fitted
  int flameActiveLow = 1;
} cfg;
Preferences prefs;

// ---------------- motion engine ----------------
enum StepType { ST_TURN, ST_TILT, ST_WAIT, ST_PEEL, ST_HOLD, ST_DONE };
struct Step { StepType type; float target; unsigned long ms; };
Step plan[24];
int qLen = 0, qPos = 0;
String activeCmd = "";
float curTilt, curTurn;
unsigned long stepStart = 0, lastMove = 0, lastBeat = 0, handClearSince = 0;
bool paused = false, hand = false, flameOn = false;

uint32_t dutyFor(float deg) {
  deg = constrain(deg, 0.0f, 180.0f);
  float us = 500.0f + deg / 180.0f * 1900.0f;
  return (uint32_t)(us / 20000.0f * (1 << SERVO_BITS));
}
void writeTilt(float d) { curTilt = d; ledcWrite(PIN_TILT, dutyFor(d)); }
void writeTurn(float d) { curTurn = d; ledcWrite(PIN_TURN, dutyFor(d)); }

void setLed(int r, int g, int b) {
  digitalWrite(PIN_R, r > 60); digitalWrite(PIN_G, g > 60); digitalWrite(PIN_B, b > 60);
}

bool busy() { return qPos < qLen; }
void clearQueue() { qLen = qPos = 0; }
void push(StepType t, float target = 0, unsigned long ms = 0) { if (qLen < 24) plan[qLen++] = {t, target, ms}; }

float frontTilt(float amount) { return cfg.tiltLevel + cfg.frontSign * amount; }
float generalTilt(float amount) { return cfg.tiltLevel - cfg.frontSign * amount; }

void startSequence(const String &name) { activeCmd = name; qPos = 0; stepStart = millis(); setLed(255, 140, 0); }

void planSort(char bin) {
  clearQueue();
  if (bin == 'D' || bin == 'R') {
    push(ST_TILT, cfg.tiltLevel);
    push(ST_TURN, bin == 'D' ? cfg.turnA : cfg.turnB);
    push(ST_TILT, frontTilt(cfg.tiltAmount));
  } else {  // General: tilt the other way on whichever axis we are on (no turn needed)
    push(ST_TILT, generalTilt(cfg.tiltAmount));
  }
  push(ST_WAIT, 0, cfg.dwellMs);
  push(ST_TILT, cfg.tiltLevel);
  push(ST_DONE);
}

void planLevel() { clearQueue(); push(ST_TILT, cfg.tiltLevel); push(ST_TURN, cfg.turnA); push(ST_DONE); }

void planShake() {
  clearQueue();
  for (int i = 0; i < 3; i++) { push(ST_TILT, cfg.tiltLevel + 8); push(ST_TILT, cfg.tiltLevel - 8); }
  push(ST_TILT, cfg.tiltLevel); push(ST_DONE);
}

void planPeel() {
  clearQueue();
  push(ST_TILT, cfg.tiltLevel);
  push(ST_TURN, cfg.turnA);
  push(ST_PEEL, frontTilt(cfg.peelMax));
  push(ST_HOLD, 0, 3000);              // wait up to 3 s for STOP from the laptop
  push(ST_TILT, cfg.tiltLevel);
  push(ST_DONE);
}

// One small step of the current plan item. Returns true when that item is finished.
bool runStep(Step &s) {
  unsigned long now = millis();
  switch (s.type) {
    case ST_TILT:
    case ST_TURN:
    case ST_PEEL: {
      unsigned long every = (s.type == ST_PEEL) ? (unsigned long)cfg.peelStepMs : (unsigned long)cfg.speedMs;
      if (now - lastMove < every) return false;
      lastMove = now;
      float &cur = (s.type == ST_TURN) ? curTurn : curTilt;
      if (fabs(cur - s.target) < 0.5f) return true;
      float next = cur + (s.target > cur ? 1.0f : -1.0f);
      if (s.type == ST_TURN) writeTurn(next); else writeTilt(next);
      return false;
    }
    case ST_WAIT:
    case ST_HOLD:
      return now - stepStart >= s.ms;
    case ST_DONE:
      return true;
  }
  return true;
}

void serviceMotion() {
  if (!busy()) return;
  if (hand) {                                     // safety: freeze while a hand is inside
    if (!paused) { paused = true; Serial.println("LOCKED"); setLed(255, 0, 0); }
    return;
  }
  if (paused) {                                   // resume 1 s after the hand has gone
    if (millis() - handClearSince < 1000) return;
    paused = false; setLed(255, 140, 0); stepStart = millis();
  }
  Step &s = plan[qPos];
  if (runStep(s)) {
    if (s.type == ST_DONE) {
      Serial.println("DONE " + activeCmd);
      activeCmd = ""; qPos = qLen; setLed(0, 255, 0);
      return;
    }
    qPos++; stepStart = millis();
  }
}

// ---------------- config ----------------
void loadCfg() {
  prefs.begin("sortlah", true);
  cfg.tiltLevel = prefs.getInt("TILT_LEVEL", cfg.tiltLevel);
  cfg.tiltAmount = prefs.getInt("TILT_AMOUNT", cfg.tiltAmount);
  cfg.frontSign = prefs.getInt("FRONT_SIGN", cfg.frontSign);
  cfg.turnA = prefs.getInt("TURN_A", cfg.turnA);
  cfg.turnB = prefs.getInt("TURN_B", cfg.turnB);
  cfg.peelMax = prefs.getInt("PEEL_MAX", cfg.peelMax);
  cfg.peelStepMs = prefs.getInt("PEEL_STEP_MS", cfg.peelStepMs);
  cfg.dwellMs = prefs.getInt("DWELL_MS", cfg.dwellMs);
  cfg.speedMs = prefs.getInt("SPEED_MS", cfg.speedMs);
  cfg.handActiveLow = prefs.getInt("HAND_LOW", cfg.handActiveLow);
  cfg.flame = prefs.getInt("FLAME", cfg.flame);
  cfg.flameActiveLow = prefs.getInt("FLAME_LOW", cfg.flameActiveLow);
  prefs.end();
}

void showCfg() {
  Serial.printf("CAL TILT_LEVEL %d\nCAL TILT_AMOUNT %d\nCAL FRONT_SIGN %d\nCAL TURN_A %d\nCAL TURN_B %d\n",
                cfg.tiltLevel, cfg.tiltAmount, cfg.frontSign, cfg.turnA, cfg.turnB);
  Serial.printf("CAL PEEL_MAX %d\nCAL PEEL_STEP_MS %d\nCAL DWELL_MS %d\nCAL SPEED_MS %d\nCAL HAND_LOW %d\nCAL FLAME %d\nCAL FLAME_LOW %d\n",
                cfg.peelMax, cfg.peelStepMs, cfg.dwellMs, cfg.speedMs, cfg.handActiveLow, cfg.flame, cfg.flameActiveLow);
}

bool setCfg(const String &key, int v) {
  int *p = nullptr;
  if (key == "TILT_LEVEL") p = &cfg.tiltLevel;      else if (key == "TILT_AMOUNT") p = &cfg.tiltAmount;
  else if (key == "FRONT_SIGN") p = &cfg.frontSign; else if (key == "TURN_A") p = &cfg.turnA;
  else if (key == "TURN_B") p = &cfg.turnB;         else if (key == "PEEL_MAX") p = &cfg.peelMax;
  else if (key == "PEEL_STEP_MS") p = &cfg.peelStepMs; else if (key == "DWELL_MS") p = &cfg.dwellMs;
  else if (key == "SPEED_MS") p = &cfg.speedMs;     else if (key == "HAND_LOW") p = &cfg.handActiveLow;
  else if (key == "FLAME") p = &cfg.flame;          else if (key == "FLAME_LOW") p = &cfg.flameActiveLow;
  if (!p) return false;
  *p = v;
  prefs.begin("sortlah", false); prefs.putInt(key.c_str(), v); prefs.end();
  return true;
}

// ---------------- commands ----------------
void serviceSensors(bool report);
void handle(String line) {
  line.trim(); line.toUpperCase();
  if (!line.length()) return;
  int sp = line.indexOf(' ');
  String cmd = sp < 0 ? line : line.substring(0, sp);
  String arg = sp < 0 ? "" : line.substring(sp + 1); arg.trim();

  if (cmd == "PING" || cmd == "STATUS") { serviceSensors(true); Serial.println("PONG"); return; }
  if (cmd == "STOP") {                          // always allowed: go level now
    clearQueue(); push(ST_TILT, cfg.tiltLevel); push(ST_DONE); startSequence("STOP"); return;
  }
  if (cmd == "LED") {
    int r = 0, g = 0, b = 0; sscanf(arg.c_str(), "%d %d %d", &r, &g, &b);
    setLed(r, g, b); Serial.println("OK"); return;
  }
  if (cmd == "CAL") {
    if (arg == "SHOW") { showCfg(); return; }
    if (arg == "RESET") { prefs.begin("sortlah", false); prefs.clear(); prefs.end(); cfg = Config(); Serial.println("OK"); return; }
    int s2 = arg.indexOf(' ');
    if (s2 > 0 && setCfg(arg.substring(0, s2), arg.substring(s2 + 1).toInt())) { Serial.println("OK"); return; }
    Serial.println("ERR CAL needs: CAL SHOW | CAL RESET | CAL <KEY> <number>"); return;
  }
  // everything below moves the tray
  if (busy()) { Serial.println("ERR BUSY " + activeCmd); return; }
  serviceSensors(false);
  if (hand) { Serial.println("LOCKED"); return; }
  if (flameOn) { Serial.println("ERR FLAME"); return; }
  if (cmd == "SORT" && (arg == "D" || arg == "R" || arg == "G")) { planSort(arg[0]); startSequence("SORT " + arg); return; }
  if (cmd == "PEEL") { planPeel(); startSequence("PEEL"); return; }
  if (cmd == "LEVEL") { planLevel(); startSequence("LEVEL"); return; }
  if (cmd == "SHAKE") { planShake(); startSequence("SHAKE"); return; }
  if (cmd == "ANGLE") {
    char which = arg.length() ? arg[0] : '?';
    String num = arg.substring(1); num.trim();
    int deg = num.toInt();
    bool isNum = num.length() > 0 && isDigit(num[0]);
    if ((which == 'T' || which == 'R') && isNum && deg >= 0 && deg <= 180) {
      clearQueue(); push(which == 'T' ? ST_TILT : ST_TURN, deg); push(ST_DONE); startSequence("ANGLE"); return;
    }
    Serial.println("ERR ANGLE needs: ANGLE T <0-180> or ANGLE R <0-180>"); return;
  }
  Serial.println("ERR UNKNOWN " + cmd);
}

String inbuf;

// Read inputs before accepting commands, and repeat their state every second.
// A newly connected laptop must not guess that a silent IR sensor is clear.
void serviceSensors(bool report) {
  bool h = (digitalRead(PIN_HAND) == (cfg.handActiveLow ? LOW : HIGH));
  if (h != hand) {
    hand = h;
    if (!hand) handClearSince = millis();
    if (!busy()) setLed(hand ? 255 : 0, hand ? 0 : 255, 0);
    Serial.printf("HAND %d\n", hand ? 1 : 0);
  } else if (report) Serial.printf("HAND %d\n", hand ? 1 : 0);
  if (cfg.flame) {
    bool f = (digitalRead(PIN_FLAME) == (cfg.flameActiveLow ? LOW : HIGH));
    if (f != flameOn || report) Serial.printf("FLAME %d\n", f ? 1 : 0);
    flameOn = f;
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_HAND, INPUT_PULLUP);
  pinMode(PIN_FLAME, INPUT_PULLUP);
  pinMode(PIN_R, OUTPUT); pinMode(PIN_G, OUTPUT); pinMode(PIN_B, OUTPUT);
  loadCfg();
  ledcAttach(PIN_TILT, SERVO_HZ, SERVO_BITS);
  ledcAttach(PIN_TURN, SERVO_HZ, SERVO_BITS);
  writeTilt(cfg.tiltLevel);
  delay(400);                                   // one servo at a time keeps the current spike low
  writeTurn(cfg.turnA);
  setLed(0, 255, 0);
  delay(300);
  Serial.println("READY");
}

void loop() {
  serviceSensors(false);
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') { if (inbuf.length()) handle(inbuf); inbuf = ""; }
    else if (inbuf.length() < 80) inbuf += c;
  }

  serviceMotion();

  if (millis() - lastBeat >= 1000) { lastBeat = millis(); serviceSensors(true); Serial.println("PONG"); }
}
