
from flask import Flask, request, jsonify, render_template_string
from datetime import datetime
from threading import Lock
import time

app = Flask(__name__)
data_lock = Lock()

# Store the latest readings received from the ESP32.
robot_data = {
    "connected": False,
    "soil_adc": None,
    "soil_status": "Waiting for robot...",
    "robot_status": "Waiting for robot...",
    "servo_angle": 0,
    "inspection_seconds": 0,
    "updated": None,
}

# Use a monotonic clock to detect when updates stop.
last_received_monotonic = None

PAGE = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PlantCare AI | Robot Dashboard</title>
<style>
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: Arial, sans-serif;
  background: #f0f5f1;
  color: #20352a;
}
header {
  background: #174c32;
  color: white;
  padding: 22px;
}
header h1 { margin: 0 0 6px; }
header p { margin: 0; color: #d7eadc; }
main { max-width: 950px; margin: auto; padding: 18px; }
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 14px;
}
.card {
  background: white;
  border-radius: 14px;
  padding: 20px;
  box-shadow: 0 2px 9px #173d2910;
}
.label { color: #627369; font-size: 14px; }
.value { font-size: 27px; font-weight: bold; margin-top: 10px; }
.status { margin-top: 12px; font-weight: bold; }
.green { color: #168044; }
.orange { color: #ad6b00; }
.red { color: #bd3838; }
.muted { color: #65746a; }
footer { padding: 18px; text-align: center; color: #65746a; }
</style>
</head>
<body>
<header>
  <h1>🌱 PlantCare AI</h1>
  <p>Smart Plant-Care Robot · Live Monitoring</p>
</header>

<main>
  <div class="grid">
    <section class="card">
      <div class="label">Robot connection</div>
      <div class="value orange" id="connection">Waiting...</div>
      <div class="status muted" id="updated">No data received yet</div>
    </section>

    <section class="card">
      <div class="label">Soil sensor ADC</div>
      <div class="value" id="adc">--</div>
      <div class="status muted" id="soilStatus">Waiting for readings</div>
    </section>

    <section class="card">
      <div class="label">Robot activity</div>
      <div class="value" id="robotStatus">Waiting for robot...</div>
      <div class="status muted" id="servo">Servo: 0°</div>
    </section>

    <section class="card">
      <div class="label">Inspection timer</div>
      <div class="value" id="timer">0 / 12 s</div>
      <div class="status muted">Timer starts after the servo reaches 100°</div>
    </section>
  </div>

  <section class="card" style="margin-top:14px">
    <h3>Inspection log</h3>
    <p id="message" class="muted">
      Waiting for the ESP32 to connect to Wi-Fi and send data.
    </p>
    <p class="muted">
      Moisture thresholds: below 1500 = very wet;
      1500–3099 = moist; 3100 or above = relatively dry.
    </p>
  </section>
</main>

<footer>PlantCare AI · ESP32 Wi-Fi monitoring</footer>

<script>
async function refreshDashboard() {
  try {
    const response = await fetch('/api/data', { cache: 'no-store' });

    if (!response.ok) {
      throw new Error('Dashboard API returned ' + response.status);
    }

    const d = await response.json();

    const connection = document.getElementById('connection');
    connection.textContent = d.connected ? 'Connected' : 'Waiting...';
    connection.className = 'value ' + (d.connected ? 'green' : 'orange');

    document.getElementById('adc').textContent =
      d.soil_adc === null ? '--' : d.soil_adc;

    const soil = document.getElementById('soilStatus');
    soil.textContent = d.soil_status;
    soil.className = 'status ' +
      (d.soil_adc === null ? 'muted' :
       d.soil_adc < 1500 ? 'red' :
       d.soil_adc < 3100 ? 'green' : 'orange');

    document.getElementById('robotStatus').textContent = d.robot_status;
    document.getElementById('servo').textContent =
      'Servo: ' + d.servo_angle + '°';

    document.getElementById('timer').textContent =
      d.inspection_seconds + ' / 12 s';

    document.getElementById('updated').textContent =
      d.updated ? 'Last update: ' + d.updated : 'No data received yet';

    document.getElementById('message').textContent =
      d.connected
        ? 'Live robot data received successfully.'
        : (d.updated
            ? 'No recent robot data. Check the ESP32 Wi-Fi connection.'
            : 'Waiting for the ESP32 to connect to Wi-Fi and send data.');

  } catch (error) {
    document.getElementById('connection').textContent = 'Server error';
    document.getElementById('connection').className = 'value red';
    document.getElementById('message').textContent =
      'Cannot reach the laptop server. Check that Flask is running.';
  }
}

refreshDashboard();
setInterval(refreshDashboard, 1000);
</script>
</body>
</html>
"""


@app.route("/")
def home():
    return render_template_string(PAGE)


@app.route("/api/data", methods=["GET"])
def get_data():
    with data_lock:
        result = robot_data.copy()
        last_seen = last_received_monotonic

    # Consider the robot connected only if data arrived recently.
    result["connected"] = (
        last_seen is not None and time.monotonic() - last_seen <= 5
    )

    return jsonify(result)


@app.route("/api/data", methods=["POST"])
def receive_data():
    global last_received_monotonic

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify({"error": "Expected JSON data"}), 400

    try:
        adc = int(payload["soil_adc"])
        angle = int(payload["servo_angle"])
        soil_status = str(payload["soil_status"])[:80]
        robot_status = str(payload["robot_status"])[:100]

        # Compatible with the current ESP32 code, which may omit this field.
        seconds = int(payload.get("inspection_seconds", 0))

        if not 0 <= adc <= 4095:
            raise ValueError("ADC out of range")
        if not 0 <= angle <= 180:
            raise ValueError("Servo angle out of range")
        if not 0 <= seconds <= 12:
            raise ValueError("Timer out of range")

    except (KeyError, TypeError, ValueError):
        app.logger.warning("Rejected invalid ESP32 payload: %s", payload)
        return jsonify({"error": "Invalid sensor data"}), 400

    with data_lock:
        robot_data.update({
            "connected": True,
            "soil_adc": adc,
            "soil_status": soil_status,
            "robot_status": robot_status,
            "servo_angle": angle,
            "inspection_seconds": seconds,
            "updated": datetime.now().strftime("%H:%M:%S"),
        })
        last_received_monotonic = time.monotonic()

    app.logger.info(
        "Received ESP32 data: soil=%s, servo=%s, status=%s",
        adc, angle, robot_status
    )

    return jsonify({"ok": True}), 200


if __name__ == "__main__":
    print("PlantCare AI dashboard starting...")
    print("On this laptop: http://127.0.0.1:5000")
    print("On your local network: use the laptop's current IPv4 address.")
    app.run(host="0.0.0.0", port=5000, debug=False)
