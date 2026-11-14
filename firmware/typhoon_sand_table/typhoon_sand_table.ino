// Typhoon Sand Table firmware: Arduino Mega 2560 + 3x A4988 (X, Y1, Y2).
// Reads one G-code line at a time over USB (115200 baud) and answers "ok" when the move is done,
// so the laptop always knows the machine is idle before it sends the next line (simple flow control).
// Supported: G0/G1 X.. Y.. F.. (mm, mm/min) | G92 X.. Y.. (set position) | M17 / M18 (motors on/off)
//            M114 (position) | M115 (firmware name)

// ---- Wiring (see docs/hardware.md) ----
// The gantry (Y) has two motors, one per side. Driver Y2 shares STEP/DIR/EN with Y1, so both always step together.
// MS1-MS3 of every A4988 tied to 5 V -> 1/16 microstep (quiet, no full-step resonance).
const int X_STEP = 2, X_DIR = 3;
const int Y_STEP = 4, Y_DIR = 5;
const int EN_PIN = 8;          // all A4988 ENABLE pins (LOW = motors on)

// ---- Calibration knobs: adjust on site ----
float STEPS_PER_MM_X = 88.9;   // measured 11.11.: 200 mm commanded at 80 -> 180 mm (fits an 18-tooth GT2 pulley). 1/16 microstep.
float STEPS_PER_MM_Y = 82.1;   // measured 11.11.: 200 mm commanded at 80 -> 195 mm. Re-check: 200 mm -> ruler 200 mm?
bool  INVERT_X = false;        // flip if the axis runs the wrong way
bool  INVERT_Y = false;
float X_MAX = 280.0, Y_MAX = 315.0;  // soft limits in mm, found by jogging 11.11. (app sets G92 X-5 Y-7 at the start-corner stops)

float feed = 1500.0;           // current speed in mm/min (25 mm/s)
long posX = 0, posY = 0;       // current position in steps
String line;

void setup() {
  pinMode(X_STEP, OUTPUT); pinMode(X_DIR, OUTPUT);
  pinMode(Y_STEP, OUTPUT); pinMode(Y_DIR, OUTPUT);
  pinMode(EN_PIN, OUTPUT); digitalWrite(EN_PIN, LOW);
  Serial.begin(115200);
  Serial.println("Typhoon Sand Table ready");
}

// Value after letter k in the line, or def if missing.
float val(const String &s, char k, float def) {
  int i = s.indexOf(k);
  return i < 0 ? def : s.substring(i + 1).toFloat();
}

void pulse(int pin) {
  digitalWrite(pin, HIGH);
  delayMicroseconds(2);
  digitalWrite(pin, LOW);
}

// Straight line at constant speed (Bresenham). No acceleration needed for slow sand drawing.
void moveTo(float xmm, float ymm) {
  xmm = constrain(xmm, 0, X_MAX);
  ymm = constrain(ymm, 0, Y_MAX);
  long tx = lround(xmm * STEPS_PER_MM_X), ty = lround(ymm * STEPS_PER_MM_Y);
  long dx = tx - posX, dy = ty - posY;
  digitalWrite(X_DIR, (dx >= 0) != INVERT_X);
  digitalWrite(Y_DIR, (dy >= 0) != INVERT_Y);
  dx = labs(dx); dy = labs(dy);
  long n = max(dx, dy);
  if (n == 0) return;
  float dist = sqrt(sq(dx / STEPS_PER_MM_X) + sq(dy / STEPS_PER_MM_Y));
  unsigned long interval = (unsigned long)(dist / (feed / 60.0) * 1e6 / n);
  if (interval < 150) interval = 150;  // speed cap (~6600 steps/s)
  long ex = 0, ey = 0;
  unsigned long next = micros();
  for (long i = 0; i < n; i++) {
    ex += dx; ey += dy;
    if (ex >= n) { ex -= n; pulse(X_STEP); }
    if (ey >= n) { ey -= n; pulse(Y_STEP); }
    next += interval;
    while ((long)(micros() - next) < 0) {}
  }
  posX = tx; posY = ty;
}

void handle(String s) {
  s.trim(); s.toUpperCase();
  int c = s.indexOf(';'); if (c >= 0) s = s.substring(0, c);
  if (s.length() == 0) { Serial.println("ok"); return; }
  if (s.startsWith("G0") || s.startsWith("G1")) {
    feed = val(s, 'F', feed);
    moveTo(val(s, 'X', posX / STEPS_PER_MM_X), val(s, 'Y', posY / STEPS_PER_MM_Y));
  } else if (s.startsWith("G92")) {
    posX = lround(val(s, 'X', posX / STEPS_PER_MM_X) * STEPS_PER_MM_X);
    posY = lround(val(s, 'Y', posY / STEPS_PER_MM_Y) * STEPS_PER_MM_Y);
  } else if (s.startsWith("M17")) {
    digitalWrite(EN_PIN, LOW);
  } else if (s.startsWith("M18") || s.startsWith("M84")) {
    digitalWrite(EN_PIN, HIGH);
  } else if (s.startsWith("M114")) {
    Serial.print("X:"); Serial.print(posX / STEPS_PER_MM_X);
    Serial.print(" Y:"); Serial.println(posY / STEPS_PER_MM_Y);
  } else if (s.startsWith("M115")) {
    Serial.println("FIRMWARE_NAME:TyphoonSandTable");
  } else {
    Serial.print("error: unknown "); Serial.println(s);
    return;
  }
  Serial.println("ok");
}

void loop() {
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\n') { handle(line); line = ""; }
    else if (ch != '\r') line += ch;
  }
}
