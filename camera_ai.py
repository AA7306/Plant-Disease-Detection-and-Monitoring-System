
import os
import time
import json
import cv2
import numpy as np
import tensorflow as tf

from tensorflow.keras.applications.mobilenet_v2 import preprocess_input

# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DISEASE_MODEL_PATH = os.path.join(
    BASE_DIR, "models", "plant_disease_model.keras"
)

CLASS_NAMES_PATH = os.path.join(
    BASE_DIR, "models", "class_names.json"
)

# ESP32-CAM stream URL
CAMERA_URL = " " # Enter the URL Here

# Minimum disease model score to display a disease name
DISEASE_MIN_CONFIDENCE = 0.60

# Rough green-pixel filter (3%)
MIN_LEAF_GREEN_RATIO = 0.03

# ============================================================
# LOAD PLANT DISEASE MODEL
# ============================================================

print("Loading plant disease model...")

disease_model = tf.keras.models.load_model(
    DISEASE_MODEL_PATH
)

with open(CLASS_NAMES_PATH, "r", encoding="utf-8") as f:
    class_names = json.load(f)

if isinstance(class_names, dict):
    class_names = [
        class_names[str(i)]
        for i in range(len(class_names))
    ]

print(f"Disease classes loaded: {len(class_names)}")
print("Plant disease model loaded successfully.")

# ============================================================
# IMAGE PREPROCESSING
# ============================================================

def prepare_image(frame):
    """Prepare an OpenCV frame for MobileNetV2."""

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    resized = cv2.resize(
        rgb,
        (224, 224)
    )

    image = np.asarray(
        resized,
        dtype=np.float32
    )

    image = preprocess_input(image)

    return np.expand_dims(image, axis=0)

# ============================================================
# CONNECT TO ESP32-CAM
# ============================================================

print("Connecting to ESP32-CAM...")

cap = cv2.VideoCapture(
    CAMERA_URL,
    cv2.CAP_FFMPEG
)

if not cap.isOpened():
    cap.release()

    print("FFmpeg failed. Trying default backend...")

    cap = cv2.VideoCapture(CAMERA_URL)

if not cap.isOpened():
    raise RuntimeError(
        "Cannot open ESP32-CAM stream. "
        "Check the camera IP and Wi-Fi connection."
    )

print("ESP32-CAM connected successfully!")

# ============================================================
# BEST RESULT TRACKER
# ============================================================

# Resets when the program starts
best_disease = None
best_confidence = 0.0

current_status = "Waiting for leaf..."
current_confidence = 0.0

print("Live AI running. Press Q to quit.")

# ============================================================
# MAIN LOOP
# ============================================================

try:
    while True:

        success, frame = cap.read()

        if not success or frame is None:
            current_status = "Waiting for camera frame..."
            current_confidence = 0.0

            time.sleep(0.1)
            continue

        # ----------------------------------------------------
        # 1. GREEN-PIXEL FILTER
        # ----------------------------------------------------

        hsv = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2HSV
        )

        lower_green = np.array(
            [25, 35, 35],
            dtype=np.uint8
        )

        upper_green = np.array(
            [95, 255, 255],
            dtype=np.uint8
        )

        green_mask = cv2.inRange(
            hsv,
            lower_green,
            upper_green
        )

        green_ratio = (
            cv2.countNonZero(green_mask)
            / green_mask.size
        )

        # ----------------------------------------------------
        # 2. BYPASS IMAGENET
        # ----------------------------------------------------

        if green_ratio < MIN_LEAF_GREEN_RATIO:

            current_status = "No green detected"
            current_confidence = 0.0

        else:

            # ------------------------------------------------
            # 3. RUN PLANT DISEASE MODEL
            # ------------------------------------------------

            batch = prepare_image(frame)

            predictions = disease_model.predict(
                batch,
                verbose=0
            )[0]

            idx = int(np.argmax(predictions))

            confidence = float(predictions[idx])
            disease = class_names[idx]

            current_confidence = confidence

            if confidence >= DISEASE_MIN_CONFIDENCE:

                current_status = disease

                # Update BEST only when the new score is higher
                if confidence > best_confidence:

                    best_disease = disease
                    best_confidence = confidence

                    print(
                        f"NEW BEST: {best_disease} | "
                        f"{best_confidence * 100:.2f}%"
                    )

            else:
                current_status = "Leaf/object - uncertain"

        # ====================================================
        # DISPLAY RESULTS
        # ====================================================

        display = frame.copy()

        cv2.putText(
            display,
            f"Current: {current_status}",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 255, 255),
            2,
            cv2.LINE_AA
        )

        if current_confidence > 0:

            cv2.putText(
                display,
                f"Disease score: {current_confidence * 100:.1f}%",
                (10, 58),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 255, 255),
                2,
                cv2.LINE_AA
            )

        if best_disease is None:

            best_text = "BEST: None yet | 0.00%"

        else:

            best_text = (
                f"BEST: {best_disease} | "
                f"{best_confidence * 100:.2f}%"
            )

        cv2.putText(
            display,
            best_text,
            (10, 88),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (0, 255, 0),
            2,
            cv2.LINE_AA
        )

        cv2.putText(
            display,
            "ImageNet: Bypassed for testing",
            (10, 118),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
            (255, 255, 0),
            1,
            cv2.LINE_AA
        )

        cv2.putText(
            display,
            f"Green pixels: {green_ratio * 100:.1f}%",
            (10, display.shape[0] - 15),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (255, 255, 255),
            1,
            cv2.LINE_AA
        )

        cv2.imshow(
            "Plant Disease AI",
            display
        )

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:

    cap.release()
    cv2.destroyAllWindows()

    print("Camera and video window closed.")
