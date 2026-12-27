
import os
import hashlib
from collections import defaultdict

dataset_path = "dataset/resize plant_leaves dataset(1545)"

image_hashes = defaultdict(list)
extensions = (".jpg", ".jpeg", ".png", ".bmp")

for root, dirs, files in os.walk(dataset_path):
    for file in files:
        if file.lower().endswith(extensions):
            path = os.path.join(root, file)

            with open(path, "rb") as image:
                file_hash = hashlib.md5(image.read()).hexdigest()

            image_hashes[file_hash].append(path)

duplicates = {
    key: paths
    for key, paths in image_hashes.items()
    if len(paths) > 1
}

print("CROPCARE AI - DUPLICATE IMAGE CHECK")
print("--------------------------------")
print("Total unique image contents:", len(image_hashes))
print("Duplicate groups:", len(duplicates))

duplicate_count = sum(len(paths) - 1 for paths in duplicates.values())
print("Extra duplicate files:", duplicate_count)

if duplicates:
    print("\nDuplicate image groups:")
    for paths in duplicates.values():
        print("\n", *paths, sep="\n")
else:
    print("\nNo exact duplicate images found.")

print("\nDuplicate check completed!")
