// Does nothing: all motor pins low, driver disabled via EN (pin 8) if wired.
const int PINS[] = {2, 3, 4, 5};
void setup() {
  for (int i = 0; i < 4; i++) { pinMode(PINS[i], OUTPUT); digitalWrite(PINS[i], LOW); }
  pinMode(8, OUTPUT); digitalWrite(8, HIGH);
  Serial.begin(115200);
  Serial.println("Stopped - no steps");
}
void loop() {}
