#include <Arduino.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include "StableInput.h"

// Pin map from the supplied firmware. Verify against the physical ESP32 first.
constexpr uint8_t SENSOR_PINS[] = {16, 17, 18, 19};
constexpr uint8_t LED_PINS[] = {25, 26, 27, 14};
constexpr uint8_t BUTTON_PINS[] = {15, 4, 23, 5};
constexpr uint8_t BUZZER_PIN = 33;
StableInput sensors[4];
StableInput buttons[4] = {StableInput(40), StableInput(40), StableInput(40), StableInput(40)};
LiquidCrystal_I2C lcd(0x27, 16, 2);
bool lcdReady = false, previousButtons[4] = {};
uint32_t ledUntil[4] = {}, buzzerUntil = 0;
bool baseline[4] = {}, baselineSet = false, occupied[4] = {};
uint32_t lastReport = 0, lastSample = 0;

void display(String first, String second) {
  if (!lcdReady) return;
  first = first.substring(0, 16); second = second.substring(0, 16);
  while (first.length() < 16) first += ' ';
  while (second.length() < 16) second += ' ';
  lcd.setCursor(0, 0); lcd.print(first);
  lcd.setCursor(0, 1); lcd.print(second);
}

void outputsOff() {
  buzzerUntil = 0;
  digitalWrite(BUZZER_PIN, LOW);
  for (uint8_t i = 0; i < 4; ++i) { ledUntil[i] = 0; digitalWrite(LED_PINS[i], LOW); }
}

void scanI2C() {
  uint8_t found = 0;
  Serial.println("I2C: SDA GPIO21, SCL GPIO22");
  for (uint8_t address = 1; address < 127; ++address) {
    Wire.beginTransmission(address);
    if (Wire.endTransmission() == 0) { Serial.printf("I2C direccion=0x%02X\n", address); ++found; }
  }
  if (!found) Serial.println("I2C: no se detectaron dispositivos. Revisar cableado/alimentacion.");
}

void setup() {
  Serial.begin(115200);
  // Outputs start off. Only explicit serial commands enable brief test pulses.
  digitalWrite(BUZZER_PIN, LOW);
  pinMode(BUZZER_PIN, OUTPUT);
  for (uint8_t i = 0; i < 4; ++i) {
    digitalWrite(LED_PINS[i], LOW);
    pinMode(LED_PINS[i], OUTPUT);
    pinMode(SENSOR_PINS[i], INPUT);
    pinMode(BUTTON_PINS[i], INPUT_PULLUP);
  }
  Wire.begin(21, 22); Wire.setTimeOut(20);
  Wire.beginTransmission(0x27);
  lcdReady = Wire.endTransmission() == 0;
  if (lcdReady) { lcd.init(); lcd.backlight(); display("Diagnostico", "4 casillas"); }
  Serial.println("DISPENSALUD: DIAGNOSTICO MONTAJE V2. Sin Wi-Fi, Firebase ni cambios de stock.");
  Serial.printf("LCD esperado 0x27: %s\n", lcdReady ? "detectado; comprobar texto" : "no detectado; usar i");
  Serial.println("Sin manos cerca, espere 2 s y envie c para fijar referencia.");
  Serial.println("Luego acerque y retire la mano de UNA casilla a la vez.");
  Serial.println("Comandos: 1..4 LED 2 s | b buzzer 200 ms | p LCD | i I2C | 0 apagar salidas | c referencia");
  Serial.println("Los botones fisicos imprimen PULSADO/SUELTO. Registrar sector/color real, sin asumir orden.");
  Serial.println("No se interpreta HIGH/LOW como una pastilla tomada.");
}

void loop() {
  const uint32_t now = millis();
  if (uint32_t(now - lastSample) < 5) return;
  lastSample = now;
  for (uint8_t i = 0; i < 4; ++i) {
    if (ledUntil[i] && int32_t(now - ledUntil[i]) >= 0) { digitalWrite(LED_PINS[i], LOW); ledUntil[i] = 0; }
    buttons[i].update(digitalRead(BUTTON_PINS[i]) == LOW, now);
    if (buttons[i].ready() && buttons[i].value() != previousButtons[i]) {
      previousButtons[i] = buttons[i].value();
      Serial.printf("BOTON C%u GPIO%u: %s ms=%lu\n", i + 1, BUTTON_PINS[i], previousButtons[i] ? "PULSADO" : "SUELTO", (unsigned long)now);
      display("Boton C" + String(i + 1), previousButtons[i] ? "Pulsado" : "Suelto");
    }
    sensors[i].update(digitalRead(SENSOR_PINS[i]) == HIGH, now);
    if (!baselineSet || !sensors[i].settled(now)) continue;
    const bool changed = sensors[i].value() != baseline[i];
    if (changed != occupied[i]) {
      occupied[i] = changed;
      Serial.printf("CASILLA %u: %s (senal estable >=150 ms)\n", i + 1,
                    changed ? "CAMBIO RESPECTO A REFERENCIA" : "VOLVIO A REFERENCIA");
      display("Sensor C" + String(i + 1), changed ? "Cambio detectado" : "Vuelve a reposo");
    }
  }
  if (buzzerUntil && int32_t(now - buzzerUntil) >= 0) { digitalWrite(BUZZER_PIN, LOW); buzzerUntil = 0; }
  if (Serial.available()) {
    const char command = Serial.read();
    if (command == '?') {
      Serial.println("DISPENSALUD: DIAGNOSTICO MONTAJE V2. Sin Wi-Fi, Firebase ni cambios de stock.");
      Serial.println("1..4 LED | b buzzer | p LCD | i I2C | 0 apagar | c referencia | ? ayuda");
    }
    if (command >= '1' && command <= '4') {
      const uint8_t slot = command - '1';
      digitalWrite(LED_PINS[slot], HIGH); ledUntil[slot] = now + 2000;
      Serial.printf("LED C%u GPIO%u: prueba 2 s. Anotar color y sector.\n", slot + 1, LED_PINS[slot]);
      display("LED C" + String(slot + 1), "Prueba 2 segundos");
    }
    if (command == 'b' || command == 'B') {
      digitalWrite(BUZZER_PIN, HIGH); buzzerUntil = now + 200;
      Serial.println("BUZZER GPIO33: prueba 200 ms. Comprobar sonido.");
    }
    if (command == '0') { outputsOff(); Serial.println("Todas las salidas de prueba apagadas."); }
    if (command == 'p' || command == 'P') {
      display("DispenSalud", "Prueba LCD 16x2");
      Serial.println("LCD: comprobar visualmente ambas lineas. Direccion configurada 0x27.");
    }
    if (command == 'i' || command == 'I') scanI2C();
    if (command == 'c' || command == 'C') {
      bool settled = true;
      for (const auto &sensor : sensors) settled &= sensor.settled(now);
      if (!settled) Serial.println("Referencia rechazada: espere una senal estable.");
      else {
        for (uint8_t i = 0; i < 4; ++i) {
          baseline[i] = sensors[i].value();
          occupied[i] = false;
        }
        baselineSet = true;
        Serial.println("Referencia fijada. No se guarda al apagar el equipo.");
        for (uint8_t i = 0; i < 4; ++i) Serial.printf("REPOSO C%u GPIO%u=%u\n", i + 1, SENSOR_PINS[i], baseline[i]);
      }
    }
  }
  if (uint32_t(now - lastReport) >= 500) {
    lastReport = now;
    Serial.printf("ms=%lu", (unsigned long)now);
    for (uint8_t i = 0; i < 4; ++i) {
      Serial.printf(" | C%u GPIO%u raw=%u estable=%d boton=%u", i + 1,
        SENSOR_PINS[i], digitalRead(SENSOR_PINS[i]),
        sensors[i].ready() ? int(sensors[i].value()) : -1,
        digitalRead(BUTTON_PINS[i]) == LOW);
    }
    Serial.println();
  }
}
