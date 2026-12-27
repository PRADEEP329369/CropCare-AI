
import os
import pandas as pd
from sklearn.model_selection import train_test_split

dataset_path = "dataset/resize plant_leaves dataset(1545)"

image_paths = []
labels = []
crops = []
diseases = []

extensions = (".jpg", ".jpeg", ".png", ".bmp")

for crop in sorted(os.listdir(dataset_path)):
    crop_path = os.path.join(dataset_path, crop)

    if not os.path.isdir(crop_path):
        continue

    for disease in sorted(os.listdir(crop_path)):
        disease_path = os.path.join(crop_path, disease)

        if not os.path.isdir(disease_path):
            continue

        for file in os.listdir(disease_path):
            if file.lower().endswith(extensions):
                image_paths.append(
                    os.path.join(disease_path, file)
                )

                crop_label = crop.split("(")[0].strip()
                disease_label = disease.split("(")[0].strip()

                label = (
                    crop_label.replace(" ", "_")
                    + "__"
                    + disease_label.replace(" ", "_")
                )

                labels.append(label)
                crops.append(crop_label)
                diseases.append(disease_label)

data = pd.DataFrame({
    "image_path": image_paths,
    "crop": crops,
    "disease": diseases,
    "label": labels
})

train_data, test_data = train_test_split(
    data,
    test_size=0.20,
    random_state=42,
    stratify=data["label"]
)

os.makedirs("dataset/splits", exist_ok=True)

train_data.to_csv(
    "dataset/splits/train.csv", index=False
)

test_data.to_csv(
    "dataset/splits/test.csv", index=False
)

print("CROPCARE AI - DATASET PREPARATION")
print("--------------------------------")
print("Total images:", len(data))
print("Total classes:", data["label"].nunique())
print("Training images:", len(train_data))
print("Testing images:", len(test_data))

print("\nTraining images per class:")
print(train_data["label"].value_counts().sort_index())

print("\nTesting images per class:")
print(test_data["label"].value_counts().sort_index())

print("\nDataset preparation completed!")
