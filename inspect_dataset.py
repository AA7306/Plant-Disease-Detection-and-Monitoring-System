
from pathlib import Path

# This matches the folder structure in your screenshot
PROJECT_DIR = Path(__file__).parent
DATASET_DIR = (
    PROJECT_DIR
    / "New Plant Diseases Dataset(Augmented)"
    / "selected"
)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

for split in ["train", "valid"]:
    split_dir = DATASET_DIR / split

    print(f"\n--- {split.upper()} ---")
    print("Path:", split_dir)
    
    if not split_dir.exists():
        print("ERROR: Folder not found!")
        continue

    total_images = 0

    for class_dir in sorted(split_dir.iterdir()):
        if not class_dir.is_dir():
            continue

        name = class_dir.name.lower()

        # Keep only potato, tomato, and bell pepper classes
        if not (
            name.startswith("potato")
            or name.startswith("tomato")
            or name.startswith("pepper")
        ):
            continue

        count = sum(
            1 for file in class_dir.rglob("*")
            if file.is_file()
            and file.suffix.lower() in IMAGE_EXTENSIONS
        )

        total_images += count
        print(f"{class_dir.name}: {count} images")

    print("Total selected images:", total_images)
