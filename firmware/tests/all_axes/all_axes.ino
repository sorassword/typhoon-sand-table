// All axes, one after the other: X 1 turn (~4 cm) forward + back, then Y (Y1 + Y2) half a turn (~2 cm) forward + back.
// Full step (MS1-3 free). Pins: X STEP 2 / DIR 3, Y STEP 4 / DIR 5, EN 8 (all drivers).
const int X_STEP = 2, X_DIR = 3, Y_STEP = 4, Y_DIR = 5, EN = 8;
const unsigned long STEP_US = 10000;  // 100 full steps/s

void move(const char *name, int stepPin, int dirPin, int steps, bool forward) {
  Serial.print(name); Serial.println(forward ? " forward" : " back");
  digitalWrite(dirPin, forward ? HIGH : LOW);
  delay(5);
  for (int i = 0; i < steps; i++) {
    digitalWrite(stepPin, HIGH); delayMicroseconds(5); digitalWrite(stepPin, LOW);
    delayMicroseconds(STEP_US - 5);
  }
  delay(1500);
}

void setup() {
  pinMode(X_STEP, OUTPUT); pinMode(X_DIR, OUTPUT); pinMode(Y_STEP, OUTPUT); pinMode(Y_DIR, OUTPUT);
  pinMode(EN, OUTPUT); digitalWrite(EN, LOW);   // LOW = drivers on
  Serial.begin(115200);
  Serial.println("All-axes test starting");
}

void loop() {
  move("X", X_STEP, X_DIR, 200, true);
  move("X", X_STEP, X_DIR, 200, false);
  move("Y", Y_STEP, Y_DIR, 100, true);
  move("Y", Y_STEP, Y_DIR, 100, false);
}
