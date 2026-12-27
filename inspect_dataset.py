
import os

dataset_path = "dataset/resize plant_leaves dataset(1545)"
image_extensions = (".jpg", ".jpeg", ".png", ".bmp")

print("CROPCARE AI - DATASET INSPECTION")
print("--------------------------------")

total_images = 0
total_classes = 0

for crop in os.listdir(dataset_path):
    crop_path = os.path.join(dataset_path, crop)

    if os.path.isdir(crop_path):
        print("\nCrop:", crop)

        for disease in os.listdir(crop_path):
            disease_path = os.path.join(crop_path, disease)

            if os.path.isdir(disease_path):
                images = [
                    f for f in os.listdir(disease_path)
                    if f.lower().endswith(image_extensions)
                ]

                print("  ", disease, ":", len(images), "images")

                total_images += len(images)
                total_classes += 1

print("\n--------------------------------")
print("Total categories:", total_classes)
print("Total images:", total_images)
print("Inspection completed!")
