// Diagnosis: ONE full step every 500 ms, so you can watch each single step.
// Correct wiring: the shaft (tape flag) ticks 1.8 deg in the SAME direction every step, 8 ticks, then 8 back.
// Coil pairs mixed up: the shaft jerks back and forth / vibrates instead of ticking one way.
// Logs every step over USB (115200 baud).
const int X_STEP = 2, X_DIR = 3, Y_STEP = 4, Y_DIR = 5, EN = 8;
const int TICKS = 8;
const int WAIT_MS = 500;

void ticks(const char *name, int stepPin, int dirPin, bool forward) {
  digitalWrite(dirPin, forward ? HIGH : LOW);
  delay(5);
  for (int i = 1; i <= TICKS; i++) {
    digitalWrite(stepPin, HIGH); delayMicroseconds(20); digitalWrite(stepPin, LOW);
    Serial.print(name); Serial.print(forward ? " forward " : " back "); Serial.print(i); Serial.print("/"); Serial.println(TICKS);
    delay(WAIT_MS);
  }
  delay(1500);
}

void setup() {
  pinMode(X_STEP, OUTPUT); pinMode(X_DIR, OUTPUT); pinMode(Y_STEP, OUTPUT); pinMode(Y_DIR, OUTPUT);
  pinMode(EN, OUTPUT); digitalWrite(EN, LOW);
  Serial.begin(115200);
  Serial.println("Diagnosis: 1 step every 0.5 s");
}

void loop() {
  ticks("X", X_STEP, X_DIR, true);
  ticks("X", X_STEP, X_DIR, false);
  ticks("Y", Y_STEP, Y_DIR, true);
  ticks("Y", Y_STEP, Y_DIR, false);
}
