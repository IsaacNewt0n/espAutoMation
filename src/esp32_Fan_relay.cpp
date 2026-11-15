#include <Arduino.h>

const int relay = 26;

void setup() {
  Serial.begin(115200);
  pinMode(relay, OUTPUT);
}

void loop() {
  digitalWrite(relay, LOW);
  Serial.println("Relay on");
  delay(5000);
  digitalWrite(relay, HIGH);
  Serial.println("Relay off");
  delay(5000);
}
