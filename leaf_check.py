
import cv2
import numpy as np

CAMERA_URL = " " #Enter the URL here

cap = cv2.VideoCapture(CAMERA_URL)

if not cap.isOpened():
    print("Cannot connect to camera. Check its IP and Wi-Fi.")
    raise SystemExit(1)

print("Camera connected. Press Q to quit.")

try:
    while True:
        ok, frame = cap.read()
        if not ok:
            print("Could not read camera frame.")
            break

        # Convert the image to HSV color space.
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        # Rough range for green objects.
        lower_green = np.array([25, 35, 35])
        upper_green = np.array([95, 255, 255])
        mask = cv2.inRange(hsv, lower_green, upper_green)

        green_ratio = cv2.countNonZero(mask) / mask.size

        if green_ratio > 0.05:
            status = "GREEN OBJECT DETECTED - CHECK FOR LEAF"
        else:
            status = "NO CLEAR GREEN OBJECT - SKIP PREDICTION"

        cv2.putText(
            frame, status, (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX, 0.55,
            (0, 255, 0) if green_ratio > 0.05 else (0, 0, 255),
            2
        )
        cv2.putText(
            frame, f"Green pixels: {green_ratio:.1%}", (10, 60),
            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2
        )

        cv2.imshow("Plant Check - Test", frame)
        cv2.imshow("Green Mask", mask)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    cap.release()
    cv2.destroyAllWindows()
