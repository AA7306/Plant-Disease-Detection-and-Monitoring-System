
from pathlib import Path
import json
import tensorflow as tf

project_dir = Path(__file__).parent
model_path = project_dir / "models" / "plant_disease_model.keras"
classes_path = project_dir / "models" / "class_names.json"

model = tf.keras.models.load_model(model_path)

with open(classes_path, "r", encoding="utf-8") as f:
    class_names = json.load(f)

print("Model loaded successfully!")
print("Number of classes:", len(class_names))
print("Model input shape:", model.input_shape)
print("Model output shape:", model.output_shape)
print("\nClasses:")
for name in class_names:
    print("-", name)
