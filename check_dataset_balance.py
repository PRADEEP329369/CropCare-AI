
import os

dataset_path = "dataset/resize plant_leaves dataset(1545)"

print("CROPCARE AI - DATASET BALANCE")
print("--------------------------------")

for crop in sorted(os.listdir(dataset_path)):
    crop_path = os.path.join(dataset_path, crop)

    if os.path.isdir(crop_path):
        print("\n" + crop)

        for disease in sorted(os.listdir(crop_path)):
            disease_path = os.path.join(crop_path, disease)

            if os.path.isdir(disease_path):
                count = len([
                    f for f in os.listdir(disease_path)
                    if f.lower().endswith((".jpg", ".jpeg", ".png"))
                ])

                train_count = int(count * 0.8)
                test_count = count - train_count

                print(
                    f"{disease}: {count} images | "
                    f"Training: {train_count} | Testing: {test_count}"
                )

print("\nBalance check completed!")
