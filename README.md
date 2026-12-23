# PlantCare AI – Smart Plant Monitoring and Disease Detection Robot

PlantCare AI is an IoT-based plant monitoring project that combines camera-based plant disease classification, soil-moisture sensing, ESP32 robot control, and a Flask web dashboard.

The system is designed to inspect plants, collect soil readings, classify visible leaf conditions, and record inspection reports. The ESP32 handles the robot and sensor hardware, while a computer running Python hosts the web application and performs image classification.

## Features

- **Plant disease classification:** Uses a trained MobileNetV2-based TensorFlow/Keras model to classify leaf images into 15 classes covering pepper, potato, and tomato plants.
- **Leaf presence filtering:** Applies a simple green-pixel filter before classification to help reject frames without visible green foliage.
- **Soil-moisture monitoring:** Reads the soil sensor's analog value and converts it into an estimated moisture percentage using configurable calibration values.
- **Robot telemetry:** Receives ESP32 data including soil readings, robot state, servo angle, and IR sensor state.
- **Live camera view:** Displays the ESP32-CAM stream in the main dashboard and captures images for analysis.
- **Inspection history:** Stores inspection results in a local SQLite database.
- **Report export:** Provides a CSV export of recorded inspection data.
- **Robot dashboard:** Includes a separate lightweight dashboard for viewing ESP32 telemetry.

## System Architecture

```text
                    ESP32-CAM
                 (camera stream)
                       |
                       v
+----------------------+-----------------------+
|          Computer / Python application       |
|                                              |
|  Flask dashboard -> Camera capture           |
|                    -> OpenCV preprocessing   |
|                    -> MobileNetV2 model      |
|                    -> Disease prediction     |
|                    -> SQLite report storage  |
+----------------------+-----------------------+
                       ^
                       | Wi-Fi / HTTP
                       |
+----------------------+-----------------------+
|                    ESP32                     |
|                                              |
|  Soil moisture sensor | IR sensor | Servo    |
|  Motor control        | Wi-Fi telemetry      |
+----------------------------------------------+
```

## Repository Structure

```text
plant_disease/
├── app.py                         # Main Flask application and inspection dashboard
├── camera_ai.py                   # Standalone camera-based disease detection
├── inspect_dataset.py             # Dataset inspection utility
├── leaf_check.py                  # Leaf/image checking utility
├── predict_leaf.py                # Predict disease from a leaf image
├── robot_dashboard.py             # Standalone ESP32 telemetry dashboard
├── train.py                       # MobileNetV2 model training script
├── test_model.py                  # Model test utility
├── models/
│   ├── plant_disease_model.keras  # Trained Keras model
│   └── class_names.json           # Class labels in model output order
├── templates/
│   └── index.html                 # Main Flask dashboard
├── sketch_oct28a/
│   └── sketch_oct28a.ino          # ESP32 robot firmware
├── requirements.txt
└── README.md
```

Runtime files such as `plant_reports.db` and captured images are created by the application and are not required in the repository.

## Model Classes

The included model predicts one of the following 15 classes:

1. Pepper bell – Bacterial spot
2. Pepper bell – Healthy
3. Potato – Early blight
4. Potato – Late blight
5. Potato – Healthy
6. Tomato – Bacterial spot
7. Tomato – Early blight
8. Tomato – Late blight
9. Tomato – Leaf Mold
10. Tomato – Septoria leaf spot
11. Tomato – Spider mites (two-spotted spider mite)
12. Tomato – Target Spot
13. Tomato – Tomato Yellow Leaf Curl Virus
14. Tomato – Tomato mosaic virus
15. Tomato – Healthy

The model is an image-classification aid. Predictions should be checked before taking plant-treatment decisions; lighting, image quality, leaf condition, and the training data can affect results.

## Hardware

The firmware and application indicate the following hardware components:

- ESP32 development board
- ESP32-CAM (camera stream)
- Soil-moisture sensor connected to an analog input
- IR sensor used for line/track detection
- Servo motor for positioning the soil probe
- Motor driver and DC motors for robot movement
- Computer or laptop to run the Python application and dashboard

### Firmware Pin Configuration

The current ESP32 sketch defines these pins. Confirm the wiring matches before powering the robot.

| Component | ESP32 GPIO |
|---|---:|
| Motor driver IN1 | 25 |
| Motor driver IN2 | 26 |
| Motor driver IN3 | 32 |
| Motor driver IN4 | 33 |
| IR sensor | 34 |
| Servo signal | 13 |
| Soil sensor analog output | 35 |

## Software Requirements

- Python 3.10 or 3.11 (recommended for the pinned TensorFlow dependency)
- pip
- Arduino IDE with ESP32 board support
- Required Arduino libraries:
  - `WiFi` (provided by the ESP32 Arduino core)
  - `HTTPClient` (provided by the ESP32 Arduino core)
  - `ESP32Servo`

The Python dependencies are listed in `requirements.txt`.

## Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/<your-username>/<your-repository>.git
   cd <your-repository>
   ```

2. Create a virtual environment:

   **Windows**

   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   ```

   **Linux**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Upgrade pip and install dependencies:

   ```bash
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

## Configuration

Before running the project, update the local network settings in the relevant source files to match your setup:

- In `app.py`, set `CAM_IP` to the IP address of the ESP32-CAM.
- In `sketch_oct28a/sketch_oct28a.ino`, set the Wi-Fi SSID and password and set `SERVER_URL` to the computer's LAN IP address followed by `/api/data`.
- In `camera_ai.py`, update `CAMERA_URL` if you use the standalone camera detection script.
- Ensure the computer and ESP32 devices are connected to the same network and that the computer firewall allows the Flask port.

**Security:** Never commit real Wi-Fi passwords, API keys, or other credentials. Keep local credentials out of source control and replace any example placeholders on your own device. If a credential was previously committed or shared, rotate it.

The soil calibration and watering parameters in `app.py` (including `WET_ADC`, `DRY_ADC`, `TARGET_PCT`, and `POT_SOIL_ML`) are starting values. Calibrate them for the sensor, soil, and pot being used before relying on the displayed moisture percentage or water estimate.

## Running the Main Application

From the project root, activate the virtual environment and run:

```bash
python app.py
```

Open the dashboard in a browser:

```text
http://127.0.0.1:5000
```

To access it from another device on the same local network, use the computer's LAN IP address and port `5000`.

The main application exposes these endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Main monitoring dashboard |
| POST | `/api/data` | Receive ESP32 telemetry |
| GET | `/api/status` | Current robot, sensor, and camera status |
| GET | `/api/reports` | Recent inspection reports |
| POST | `/api/capture_now` | Start a manual capture and analysis |
| GET | `/api/export.csv` | Download inspection history as CSV |
| GET | `/captures/<filename>` | View a saved capture |

## Optional Scripts

These scripts are separate entry points and are not required to start the main dashboard:

```bash
python camera_ai.py
```

Runs the standalone camera-based disease detection script.

```bash
python robot_dashboard.py
```

Runs the lightweight robot telemetry dashboard. It also uses port `5000` by default, so do not run it at the same time as `app.py` unless you change one application's port.

Other utilities:

```bash
python predict_leaf.py
python inspect_dataset.py
python leaf_check.py
python test_model.py
```

Check each script's source for its expected input or camera configuration before running it.

## Training the Model

`train.py` expects a dataset arranged into `train` and `valid` folders under:

```text
New Plant Diseases Dataset(Augmented)/selected/
├── train/
│   ├── Pepper__bell___Bacterial_spot/
│   ├── ...
└── valid/
    ├── Pepper__bell___Bacterial_spot/
    ├── ...
```

The dataset itself is not included in this repository. Place the dataset in the expected directory structure before running:

```bash
python train.py
```

The training script uses 224 × 224 images, batch size 16, and up to 5 epochs. It loads ImageNet-pretrained MobileNetV2 weights, freezes the base network, and trains a classification head. The trained model and class-name file are saved in the `models/` directory.

## Database and Captures

When `app.py` runs, it creates the SQLite database `plant_reports.db` and the `captures/` directory if they do not already exist. These contain locally generated inspection records and images. They are runtime data, not source files.

## Troubleshooting

- **Model loading fails:** Confirm that `models/plant_disease_model.keras` and `models/class_names.json` exist and that the installed TensorFlow version is compatible with the model.
- **Camera unavailable:** Check the ESP32-CAM power, Wi-Fi connection, IP address, and camera stream endpoint.
- **ESP32 offline in dashboard:** Confirm the ESP32 Wi-Fi credentials, `SERVER_URL`, computer LAN IP, and firewall settings.
- **No soil readings:** Check the sensor wiring and analog pin configuration, and confirm that the ESP32 is sending telemetry.
- **Incorrect moisture percentage:** Recalibrate `WET_ADC` and `DRY_ADC` for the actual sensor and soil conditions.
- **Port already in use:** Stop the other Flask application or configure it to use a different port.

## Limitations

- The project depends on local Wi-Fi connectivity between the ESP32 devices and the computer.
- Camera IP addresses and soil calibration values must be configured for the deployment environment.
- The model covers the 15 classes listed above; it does not identify every plant species or disease.
- The watering quantity is an estimate based on configured values, not a direct measurement of soil water content.
- Hardware behavior should be tested in a safe environment before unattended operation.

## License

No license has been specified yet. Add a license file before allowing others to reuse, modify, or distribute this project.
