import os, io, csv, json, time, socket, sqlite3, statistics, threading
from datetime import datetime

import cv2
import numpy as np
import requests
import tensorflow as tf
from flask import Flask, request, jsonify, render_template, send_from_directory, Response
from tensorflow.keras.applications.mobilenet_v2 import preprocess_input

# ================= CONFIG =================
BASE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE, "models", "plant_disease_model.keras")
CLASS_PATH = os.path.join(BASE, "models", "class_names.json")
IMG_DIR = os.path.join(BASE, "captures")
DB = os.path.join(BASE, "plant_reports.db")

CAM_IP = "10.19.128.136"
STREAM_URL = f"http://{CAM_IP}:81/stream"      # live view (browser)
CAPTURE_URL = f"http://{CAM_IP}/capture"       # single still image

MIN_CONF = 0.60          # below this -> "Uncertain"
MIN_GREEN = 0.03         # below this -> "No leaf detected"
NUM_SHOTS = 3            # photos taken per inspection; best one is kept
DONE_TIMEOUT = 10        # fallback: seconds of silence = inspection over
VERY_WET, DRY = 1500, 3100       # same thresholds as the ESP32 code
WET_ADC, DRY_ADC = 1200, 4095    # calibration for the % gauge (adjust!)
POT_SOIL_ML = 1000       # approx. volume of soil in the pot (ml) - ADJUST for your plant
TARGET_PCT = 60          # moisture % to aim for when watering
MAX_WATER_ML = 500       # never recommend more than this in one go
ESP_TIMEOUT = 6          # seconds without any packet = ESP32 offline

os.makedirs(IMG_DIR, exist_ok=True)
lock = threading.Lock()

# ================= MODEL =================
print("Loading model...")
model = tf.keras.models.load_model(MODEL_PATH)
with open(CLASS_PATH, encoding="utf-8") as f:
    class_names = json.load(f)
if isinstance(class_names, dict):
    class_names = [class_names[str(i)] for i in range(len(class_names))]
print(f"Model ready, {len(class_names)} classes")


def classify(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([25, 35, 35], np.uint8), np.array([95, 255, 255], np.uint8))
    green = cv2.countNonZero(mask) / mask.size
    if green < MIN_GREEN:
        return "No leaf detected", 0.0
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    x = preprocess_input(cv2.resize(rgb, (224, 224)).astype(np.float32))
    p = model.predict(x[None], verbose=0)[0]
    i = int(np.argmax(p))
    if p[i] < MIN_CONF:
        return "Uncertain - retake", float(p[i])
    return class_names[i], float(p[i])


def grab_frame():
    try:
        r = requests.get(CAPTURE_URL, timeout=5)
        img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
        if img is not None:
            return img
    except requests.RequestException:
        pass
    cap = cv2.VideoCapture(STREAM_URL)       # fallback: one frame from stream
    ok, img = cap.read()
    cap.release()
    return img if ok else None


# ================= DATABASE =================
def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


with db() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS reports(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, soil_adc INTEGER, soil_pct INTEGER,
        soil_status TEXT, disease TEXT, confidence REAL, image TEXT, source TEXT, water_ml INTEGER)""")
    try:
        c.execute("ALTER TABLE reports ADD COLUMN water_ml INTEGER")
    except sqlite3.OperationalError:
        pass


def soil_status(adc):
    return "VERY WET" if adc < VERY_WET else "MOIST" if adc < DRY else "DRY - WATER NEEDED"


def water_ml(pct):
    if pct >= TARGET_PCT:
        return 0
    return min(MAX_WATER_ML, int(round((TARGET_PCT - pct) / 100 * POT_SOIL_ML / 10.0)) * 10)


def soil_pct(adc):
    return int(max(0, min(100, (DRY_ADC - adc) / (DRY_ADC - WET_ADC) * 100)))


# ================= STATE =================
state = {"soil_adc": None, "robot_status": "WAITING", "last_seen": None, "last_packet": 0,
         "session": [], "active": False, "capturing": False,
         "servo": 0, "ir": None, "cam_ok": False}


def run_capture(adc, source):
    try:
        best = (None, -1.0, None)
        for _ in range(NUM_SHOTS):
            frame = grab_frame()
            if frame is not None:
                label, conf = classify(frame)
                if conf > best[1]:
                    best = (label, conf, frame)
            time.sleep(0.6)
        label, conf, frame = best
        name = ""
        if frame is not None:
            name = datetime.now().strftime("%Y%m%d_%H%M%S") + ".jpg"
            cv2.imwrite(os.path.join(IMG_DIR, name), frame)
        else:
            label, conf = "Camera unreachable", 0.0
        with db() as c:
            c.execute("INSERT INTO reports(ts,soil_adc,soil_pct,soil_status,disease,confidence,image,source,water_ml) "
                      "VALUES(?,?,?,?,?,?,?,?,?)",
                      (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), adc, soil_pct(adc),
                       soil_status(adc), label, max(conf, 0.0), name, source, water_ml(soil_pct(adc))))
        print(f"Report saved: soil={adc} disease={label} {conf:.2f}")
    finally:
        state["capturing"] = False


def finish(source="auto"):
    with lock:
        if state["capturing"] or (source != "manual" and not state["active"]):
            return False
        s = state["session"]
        if len(s) > 4:
            s = s[2:]                      # skip the first settling readings
        adc = int(statistics.median(s)) if s else state["soil_adc"]
        state.update(session=[], active=False)
        if adc is not None:
            state["soil_adc"] = adc        # dashboard keeps the in-soil result
        if adc is None:
            return False
        state["capturing"] = True
    threading.Thread(target=run_capture, args=(adc, source), daemon=True).start()
    return True


def watchdog():
    while True:
        time.sleep(1)
        if state["active"] and time.time() - state["last_packet"] > DONE_TIMEOUT:
            finish("timeout")


def cam_check():
    while True:
        try:
            socket.create_connection((CAM_IP, 80), timeout=1.5).close()
            state["cam_ok"] = True
        except OSError:
            state["cam_ok"] = False
        time.sleep(4)


threading.Thread(target=cam_check, daemon=True).start()
threading.Thread(target=watchdog, daemon=True).start()

# ================= WEB =================
app = Flask(__name__)


@app.route("/")
def index():
    return render_template("index.html", stream_url=STREAM_URL)


@app.post("/api/data")
def api_data():
    d = request.get_json(force=True, silent=True) or {}
    status = d.get("robot_status", "")
    with lock:
        # only trust soil values sent while the probe is in the soil
        if status == "INSPECTING" and "soil_adc" in d:
            state["soil_adc"] = int(d["soil_adc"])
        state.update(servo=d.get("servo_angle", state["servo"]), ir=d.get("ir_black", state["ir"]),
                     robot_status=status, last_packet=time.time(),
                     last_seen=datetime.now().strftime("%H:%M:%S"))
        if status == "INSPECTING":
            state["active"] = True
            state["session"].append(state["soil_adc"])
    # DONE packet, or a heartbeat arriving after inspection packets = inspection finished
    if status == "INSPECTION_DONE" or (status in ("MOVING", "STOPPED") and state["active"]):
        finish("auto")
    return jsonify(ok=True)


@app.get("/api/status")
def api_status():
    adc = state["soil_adc"]
    return jsonify(adc=adc, status=soil_status(adc) if adc is not None else "-",
                   pct=soil_pct(adc) if adc is not None else 0,
                   robot=state["robot_status"], last_seen=state["last_seen"],
                   capturing=state["capturing"], target=TARGET_PCT, max_water=MAX_WATER_ML,
                   water=water_ml(soil_pct(adc)) if adc is not None else 0,
                   servo=state["servo"], ir=state["ir"], cam_ok=state["cam_ok"],
                   esp_ok=time.time() - state["last_packet"] < ESP_TIMEOUT)


@app.get("/api/reports")
def api_reports():
    with db() as c:
        rows = c.execute("SELECT * FROM reports ORDER BY id DESC LIMIT 200").fetchall()
    return jsonify([dict(r) for r in rows])


@app.post("/api/capture_now")
def capture_now():
    return jsonify(started=finish("manual"))


@app.get("/api/export.csv")
def export():
    with db() as c:
        rows = c.execute("SELECT ts,soil_adc,soil_pct,soil_status,disease,confidence,water_ml FROM reports ORDER BY id").fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["time", "soil_adc", "soil_pct", "soil_status", "disease", "confidence", "water_ml"])
    w.writerows([tuple(r) for r in rows])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=plant_reports.csv"})


@app.route("/captures/<path:f>")
def captures(f):
    return send_from_directory(IMG_DIR, f)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
