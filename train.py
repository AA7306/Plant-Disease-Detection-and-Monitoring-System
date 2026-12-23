
from pathlib import Path
import json
import tensorflow as tf

# ---------------- CONFIGURATION ----------------
PROJECT_DIR = Path(__file__).parent
DATASET_DIR = (
    PROJECT_DIR
    / "New Plant Diseases Dataset(Augmented)"
    / "selected"
)

TRAIN_DIR = DATASET_DIR / "train"
VALID_DIR = DATASET_DIR / "valid"
MODEL_DIR = PROJECT_DIR / "models"

IMAGE_SIZE = (224, 224)
BATCH_SIZE = 16
EPOCHS = 5
SEED = 42

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

# ---------------- CHECK FOLDERS ----------------
if not TRAIN_DIR.is_dir() or not VALID_DIR.is_dir():
    raise FileNotFoundError(
        f"Could not find train/valid folders inside {DATASET_DIR}"
    )

def get_classes(folder):
    return sorted(
        p.name for p in folder.iterdir()
        if p.is_dir()
        and p.name.lower().startswith(
            ("potato", "tomato", "pepper")
        )
    )

train_classes = get_classes(TRAIN_DIR)
valid_classes = get_classes(VALID_DIR)

if not train_classes:
    raise RuntimeError("No potato, tomato, or pepper classes found.")

if train_classes != valid_classes:
    raise RuntimeError(
        "Training and validation class folders do not match.\n"
        f"Train: {train_classes}\n"
        f"Valid: {valid_classes}"
    )

class_names = train_classes
class_to_index = {
    name: index for index, name in enumerate(class_names)
}

print(f"TensorFlow version: {tf.__version__}")
print(f"Classes: {len(class_names)}")
for name in class_names:
    print(" -", name)

# ---------------- COLLECT IMAGE PATHS ----------------
def collect_images(folder):
    paths = []
    labels = []

    for class_name in class_names:
        class_dir = folder / class_name

        for file in class_dir.rglob("*"):
            if file.is_file() and file.suffix.lower() in IMAGE_EXTENSIONS:
                paths.append(str(file))
                labels.append(class_to_index[class_name])

    return paths, labels

train_paths, train_labels = collect_images(TRAIN_DIR)
valid_paths, valid_labels = collect_images(VALID_DIR)

if not train_paths or not valid_paths:
    raise RuntimeError("No images found. Check the dataset paths.")

print(f"\nTraining images: {len(train_paths)}")
print(f"Validation images: {len(valid_paths)}")

# ---------------- BUILD TF.DATA PIPELINES ----------------
def load_image(path, label):
    image_bytes = tf.io.read_file(path)
    image = tf.io.decode_image(
        image_bytes,
        channels=3,
        expand_animations=False
    )
    image.set_shape([None, None, 3])

    image = tf.image.resize(image, IMAGE_SIZE)
    image = tf.keras.applications.mobilenet_v2.preprocess_input(
        image
    )

    return image, label

def make_dataset(paths, labels, training=False):
    dataset = tf.data.Dataset.from_tensor_slices(
        (paths, labels)
    )

    if training:
        dataset = dataset.shuffle(
            buffer_size=min(len(paths), 5000),
            seed=SEED
        )

    dataset = dataset.map(
        load_image,
        num_parallel_calls=tf.data.AUTOTUNE
    )
    dataset = dataset.batch(BATCH_SIZE)
    dataset = dataset.prefetch(tf.data.AUTOTUNE)

    return dataset

train_ds = make_dataset(
    train_paths, train_labels, training=True
)
valid_ds = make_dataset(
    valid_paths, valid_labels
)

# ---------------- BUILD MODEL ----------------
print("\nLoading MobileNetV2 pretrained weights...")

base_model = tf.keras.applications.MobileNetV2(
    input_shape=(*IMAGE_SIZE, 3),
    include_top=False,
    weights="imagenet"
)

base_model.trainable = False

inputs = tf.keras.Input(shape=(*IMAGE_SIZE, 3))
x = base_model(inputs, training=False)
x = tf.keras.layers.GlobalAveragePooling2D()(x)
x = tf.keras.layers.Dropout(0.25)(x)
outputs = tf.keras.layers.Dense(
    len(class_names),
    activation="softmax"
)(x)

model = tf.keras.Model(inputs, outputs)

model.compile(
    optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
    loss="sparse_categorical_crossentropy",
    metrics=["accuracy"]
)

model.summary()

# ---------------- TRAIN ----------------
MODEL_DIR.mkdir(parents=True, exist_ok=True)

callbacks = [
    tf.keras.callbacks.EarlyStopping(
        monitor="val_loss",
        patience=2,
        restore_best_weights=True
    )
]

print("\nStarting training...")

history = model.fit(
    train_ds,
    validation_data=valid_ds,
    epochs=EPOCHS,
    callbacks=callbacks
)

# ---------------- SAVE MODEL ----------------
model_path = MODEL_DIR / "plant_disease_model.keras"
classes_path = MODEL_DIR / "class_names.json"

model.save(model_path)

with open(classes_path, "w", encoding="utf-8") as file:
    json.dump(class_names, file, indent=2)

print("\nTraining complete!")
print("Model saved to:", model_path)
print("Class names saved to:", classes_path)
print(f"Best validation accuracy: {max(history.history['val_accuracy']):.2%}")
