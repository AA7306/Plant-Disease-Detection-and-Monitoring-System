
#include <WiFi.h>
#include <HTTPClient.h>
#include <ESP32Servo.h>

// ---------- WIFI SETTINGS ----------
const char* WIFI_SSID = " " // Enter the ID;
const char* WIFI_PASSWORD = " " // Enter the password;

// Laptop IPv4 address
const char* SERVER_URL = "http://10.19.128.94:5000/api/data";

// ---------- PIN SETTINGS ----------
const int IN1 = 25;
const int IN2 = 26;
const int IN3 = 32;
const int IN4 = 33;

const int IR_PIN = 34;
const int SERVO_PIN = 13;
const int SOIL_PIN = 35;

// ---------- SENSOR SETTINGS ----------
const int BLACK_LEVEL = HIGH;

const int VERY_WET_THRESHOLD = 1500;
const int DRY_THRESHOLD = 3100;

// ---------- TIMING ----------
const unsigned long STARTUP_WAIT = 5000;
const unsigned long LINE_LOST_TIME = 5000;
const unsigned long INSPECTION_TIME = 12000;
const unsigned long SEND_INTERVAL = 1000;

// ---------- STATE ----------
Servo scanServo;

bool inspectionDone = false;
bool lineLostTimerActive = false;

unsigned long lineLostStart = 0;
int servoAngle = 0;
const int SERVO_DOWN_ANGLE = 140;   // probe-down angle (0 -> 140 -> 0)
unsigned long lastBeat = 0;

// ---------- MOTOR FUNCTIONS ----------
void stopMotors() {
  digitalWrite(IN1, LOW);
  digitalWrite(IN2, LOW);
  digitalWrite(IN3, LOW);
  digitalWrite(IN4, LOW);
}

void moveForward() {
  digitalWrite(IN1, HIGH);
  digitalWrite(IN2, LOW);

  digitalWrite(IN3, HIGH);
  digitalWrite(IN4, LOW);
}

// ---------- SOIL SENSOR ----------
int readSoil() {
  long total = 0;

  for (int i = 0; i < 10; i++) {
    total += analogRead(SOIL_PIN);
    delay(10);
  }

  return total / 10;
}

String soilStatus(int value) {
  if (value < VERY_WET_THRESHOLD) {
    return "VERY WET";
  } else if (value < DRY_THRESHOLD) {
    return "MOIST";
  } else {
    return "RELATIVELY DRY - WATER MAY BE NEEDED";
  }
}

// ---------- WIFI ----------
void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  Serial.print("Connecting to Wi-Fi");

  unsigned long start = millis();

  while (WiFi.status() != WL_CONNECTED &&
         millis() - start < 20000) {
    delay(500);
    Serial.print(".");
  }

  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("Wi-Fi connected. ESP32 IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("Wi-Fi connection failed.");
  }
}

void ensureWiFi() {
  if (WiFi.status() != WL_CONNECTED) {
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  }
}

// ---------- SEND DATA TO LAPTOP ----------
void sendData(int soil, int angle, const char* robotStatus) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Wi-Fi unavailable; dashboard update skipped.");
    return;
  }

  WiFiClient client;
  HTTPClient http;

  http.setTimeout(1500);

  if (!http.begin(client, SERVER_URL)) {
    Serial.println("Could not start HTTP request.");
    return;
  }

  http.addHeader("Content-Type", "application/json");

  String json = "{";
  json += "\"soil_adc\":" + String(soil) + ",";
  json += "\"soil_status\":\"" + soilStatus(soil) + "\",";
  json += "\"servo_angle\":" + String(angle) + ",";
  json += "\"ir_black\":" + String(digitalRead(IR_PIN) == BLACK_LEVEL ? "true" : "false") + ",";
  json += "\"robot_status\":\"" + String(robotStatus) + "\"";
  json += "}";

  int responseCode = http.POST(json);

  Serial.print("Dashboard HTTP response: ");
  Serial.println(responseCode);

  http.end();
}

// ---------- HEARTBEAT (tells dashboard ESP32 / IR / servo are alive) ----------
void sendHeartbeat(bool onBlack) {
  if (WiFi.status() != WL_CONNECTED) {
    ensureWiFi();
    return;
  }
  WiFiClient client;
  HTTPClient http;
  http.setTimeout(400);
  if (!http.begin(client, SERVER_URL)) return;
  http.addHeader("Content-Type", "application/json");
  String json = "{\"robot_status\":\"" + String(onBlack ? "MOVING" : "STOPPED") + "\",";
  json += "\"servo_angle\":" + String(servoAngle) + ",";
  json += "\"ir_black\":" + String(onBlack ? "true" : "false") + "}";
  http.POST(json);
  http.end();
}

// ---------- SERVO SCAN ----------
void scanServoSlowly(int fromAngle, int toAngle) {
  int step = (toAngle >= fromAngle) ? 1 : -1;

  for (int angle = fromAngle; ; angle += step) {
    scanServo.write(angle);
    servoAngle = angle;
    delay(40);

    if (angle == toAngle) {
      break;
    }
  }
}

// ---------- INSPECTION ----------
void runInspection() {
  stopMotors();

  Serial.println();
  Serial.println("Black line missing for 5 seconds.");
  Serial.println("Robot stopped. Starting inspection.");

  scanServoSlowly(0, SERVO_DOWN_ANGLE);

  Serial.println("Servo at 140 degrees.");
  Serial.println("Monitoring soil for 12 seconds.");

  unsigned long inspectionStart = millis();
  unsigned long lastSend = 0;
  int lastSoil = 0;

  while (millis() - inspectionStart < INSPECTION_TIME) {
    ensureWiFi();

    int soil = readSoil();
    lastSoil = soil;

    Serial.print("Soil ADC: ");
    Serial.print(soil);
    Serial.print(" | Status: ");
    Serial.println(soilStatus(soil));

    if (millis() - lastSend >= SEND_INTERVAL) {
      sendData(soil, SERVO_DOWN_ANGLE, "INSPECTING");
      lastSend = millis();
    }

    delay(100);
  }

  Serial.println("Returning servo to 0 degrees.");
  scanServoSlowly(SERVO_DOWN_ANGLE, 0);

  stopMotors();

  // Tell the laptop the soil test is over so the camera can take photos
  delay(500);
  sendData(lastSoil, 0, "INSPECTION_DONE");
  delay(300);
  sendData(lastSoil, 0, "INSPECTION_DONE");   // repeat once in case a packet is lost

  Serial.println("Inspection complete. Waiting for black line.");

  inspectionDone = true;
  lineLostTimerActive = false;
}

// ---------- SETUP ----------
void setup() {
  Serial.begin(115200);

  pinMode(IN1, OUTPUT);
  pinMode(IN2, OUTPUT);
  pinMode(IN3, OUTPUT);
  pinMode(IN4, OUTPUT);

  pinMode(IR_PIN, INPUT);
  pinMode(SOIL_PIN, INPUT);

  analogReadResolution(12);

  scanServo.setPeriodHertz(50);
  scanServo.attach(SERVO_PIN, 500, 2400);
  scanServo.write(0);

  // Keep motors stopped during startup
  stopMotors();

  connectWiFi();

  Serial.println("Plant-care robot starting...");
  Serial.println("Waiting 5 seconds before movement.");

  delay(STARTUP_WAIT);

  stopMotors();

  Serial.println("Startup wait complete.");
  Serial.println("Black = move; white = stop.");
}

// ---------- MAIN LOOP ----------
void loop() {
  int irValue = digitalRead(IR_PIN);
  bool onBlack = (irValue == BLACK_LEVEL);

  if (millis() - lastBeat >= 2000) {
    lastBeat = millis();
    sendHeartbeat(onBlack);
  }

  // Black line detected
  if (onBlack) {
    lineLostTimerActive = false;

    if (inspectionDone) {
      inspectionDone = false;
      Serial.println("Black line detected again. Resuming movement.");
    }

    moveForward();
    return;
  }

  // White surface detected
  stopMotors();

  if (inspectionDone) {
    return;
  }

  // Start timer when black line is lost
  if (!lineLostTimerActive) {
    lineLostTimerActive = true;
    lineLostStart = millis();

    Serial.println("White detected. Motors stopped.");
  }

  // Inspect after 5 seconds without detecting black
  if (millis() - lineLostStart >= LINE_LOST_TIME) {
    runInspection();
  }
}
