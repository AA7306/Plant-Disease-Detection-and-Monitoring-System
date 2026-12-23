
from pathlib import Path
import json
import sys
import numpy as np
import tensorflow as tf

PROJECT_DIR = Path(__file__).parent
MODEL_PATH = PROJECT_DIR / "models" / "plant_disease_model.keras"
CLASSES_PATH = PROJECT_DIR / "models" / "class_names.json"

# Usage: python predict_leaf.py "path\to\leaf.jpg"
if len(sys.argv) < 2:
    print('Usage: python predict_leaf.py "path\\to\\leaf.jpg"')
    raise SystemExit(1)

image_path = Path(sys.argv[1])
if not image_path.is_file():
    print("Image not found:", image_path)
    raise SystemExit(1)

model = tf.keras.models.load_model(MODEL_PATH)
with open(CLASSES_PATH, "r", encoding="utf-8") as f:
    class_names = json.load(f)

image = tf.keras.utils.load_img(
    image_path, target_size=(224, 224), color_mode="rgb"
)
image = tf.keras.utils.img_to_array(image)
image = tf.keras.applications.mobilenet_v2.preprocess_input(image)
image = np.expand_dims(image, axis=0)

scores = model.predict(image, verbose=0)[0]
top_indices = np.argsort(scores)[::-1][:3]

print("\nTop predictions:")
for index in top_indices:
    print(f"{class_names[index]}: {scores[index] * 100:.2f}%")
