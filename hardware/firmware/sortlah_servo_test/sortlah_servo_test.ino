/*
  SortLah - 15-minute hardware test (ESP32-S3-DevKitC-1)
  ------------------------------------------------------
  Wiring:
    SG90 #1 (tilt): brown -> GND, red -> 5V, orange -> GPIO 18
    SG90 #2 (turn): brown -> GND, red -> 5V, orange -> GPIO 17
    "Avoid" IR module: GND -> GND, VCC -> 3V3, OUT -> GPIO 4

  Arduino IDE: Tools > Board > "ESP32S3 Dev Module", plug into the port labelled UART,
  Serial Monitor at 115200 baud, line ending "Newline".

  What it does:
    1. Puts BOTH servos at 90 degrees (the centre). Do this BEFORE screwing the horns on,
       then fit the horns so the tray/bracket sit straight at 90.
    2. Type in the Serial Monitor:
         1  -> sweep the tilt servo   (90 -> 40 -> 140 -> 90)
         2  -> sweep the turn servo   (90 -> 45 -> 135 -> 90)
         c  -> centre both again
    3. Wave a hand in front of the Avoid sensor: "HAND 1" / "HAND 0" is printed
       and the optional RGB module (GPIO 5/6/7) turns red / green.
  No extra libraries needed (uses the ESP32 core 3.x / 4.x LEDC functions).
*/

#if !defined(ESP_ARDUINO_VERSION_MAJOR) || ESP_ARDUINO_VERSION_MAJOR < 3
#error "Install 'esp32 by Espressif Systems' version 3.x or newer in the Boards Manager"
#endif

const int PIN_TILT = 18;
const int PIN_TURN = 17;
const int PIN_HAND = 4;

const int SERVO_HZ = 50;
const int SERVO_BITS = 14;

void servoWrite(int pin, float deg) {
  deg = constrain(deg, 0.0f, 180.0f);
  float us = 500.0f + deg / 180.0f * 1900.0f;                 // SG90: ~500..2400 us
  uint32_t duty = (uint32_t)(us / 20000.0f * (1 << SERVO_BITS));
  ledcWrite(pin, duty);
}

void sweep(int pin, int a, int b) {
  int seq[] = {90, a, b, 90};
  float cur = 90;
  for (int k = 1; k < 4; k++) {
    int target = seq[k];
    while ((int)cur != target) {
      cur += (target > cur) ? 1 : -1;
      servoWrite(pin, cur);
      delay(12);
    }
    delay(300);
  }
}

void led(uint8_t r, uint8_t g, uint8_t b) {
  // optional RGB module on GPIO 5/6/7 (the built-in light is hidden in the lid, so it is not used)
  digitalWrite(5, r > 0); digitalWrite(6, g > 0); digitalWrite(7, b > 0);
}

int lastHand = -1;

void setup() {
  Serial.begin(115200);
  delay(300);
  pinMode(PIN_HAND, INPUT_PULLUP);
  pinMode(5, OUTPUT); pinMode(6, OUTPUT); pinMode(7, OUTPUT);
  ledcAttach(PIN_TILT, SERVO_HZ, SERVO_BITS);
  ledcAttach(PIN_TURN, SERVO_HZ, SERVO_BITS);
  servoWrite(PIN_TILT, 90);
  delay(400);                       // one servo at a time keeps the current low
  servoWrite(PIN_TURN, 90);
  led(0, 0, 40);
  Serial.println("SortLah servo test ready. Both servos at 90 deg.");
  Serial.println("Type 1 = sweep tilt, 2 = sweep turn, c = centre both.");
}

void loop() {
  if (Serial.available()) {
    char c = Serial.read();
    if (c == '1') { Serial.println("Sweeping tilt servo (GPIO 18)"); sweep(PIN_TILT, 40, 140); Serial.println("done"); }
    if (c == '2') { Serial.println("Sweeping turn servo (GPIO 17)"); sweep(PIN_TURN, 45, 135); Serial.println("done"); }
    if (c == 'c') { servoWrite(PIN_TILT, 90); delay(400); servoWrite(PIN_TURN, 90); Serial.println("Centred at 90"); }
  }
  int hand = (digitalRead(PIN_HAND) == LOW) ? 1 : 0;   // the Avoid module pulls OUT low when it sees something
  if (hand != lastHand) {
    lastHand = hand;
    Serial.printf("HAND %d\n", hand);
    if (hand) led(40, 0, 0); else led(0, 40, 0);
  }
  delay(20);
}
