
import os
from PIL import Image
from collections import Counter

dataset_path = "dataset/resize plant_leaves dataset(1545)"

total_images = 0
valid_images = 0
corrupted_images = []
image_sizes = Counter()
image_formats = Counter()

for root, dirs, files in os.walk(dataset_path):
    for file in files:
        if file.lower().endswith((".jpg", ".jpeg", ".png", ".bmp")):
            total_images += 1
            path = os.path.join(root, file)

            try:
                with Image.open(path) as img:
                    img.verify()

                with Image.open(path) as img:
                    image_sizes[img.size] += 1
                    image_formats[img.format] += 1

                valid_images += 1

            except Exception:
                corrupted_images.append(path)

print("CROPCARE AI - IMAGE QUALITY CHECK")
print("--------------------------------")
print("Total images:", total_images)
print("Valid images:", valid_images)
print("Corrupted images:", len(corrupted_images))

print("\nImage dimensions:")
for size, count in image_sizes.most_common():
    print(size, ":", count, "images")

print("\nImage formats:")
for fmt, count in image_formats.items():
    print(fmt, ":", count, "images")

if corrupted_images:
    print("\nCorrupted image files:")
    for path in corrupted_images:
        print(path)

print("\nImage quality check completed!")
