
import json
import pandas as pd
import numpy as np
import tensorflow as tf
import matplotlib.pyplot as plt

from sklearn.metrics import classification_report, confusion_matrix

IMAGE_SIZE = 128
BATCH_SIZE = 16

# Load test data and class names
test_df = pd.read_csv("dataset/splits/test.csv")

with open("models/class_names.json", "r") as file:
    class_names = json.load(file)

class_to_index = {
    name: index for index, name in enumerate(class_names)
}

test_labels = test_df["label"].map(class_to_index).values

# Load the best saved model
model = tf.keras.models.load_model(
    "models/cropcare_best.keras"
)

# Prepare test images
def load_image(path, label):
    image = tf.io.read_file(path)
    image = tf.io.decode_jpeg(image, channels=3)
    image = tf.image.resize(image, (IMAGE_SIZE, IMAGE_SIZE))
    image = tf.cast(image, tf.float32) / 255.0
    return image, label

test_ds = tf.data.Dataset.from_tensor_slices(
    (test_df["image_path"].values, test_labels)
)

test_ds = test_ds.map(
    load_image,
    num_parallel_calls=tf.data.AUTOTUNE
).batch(BATCH_SIZE)

# Predict test images
predictions = model.predict(test_ds)
predicted_labels = np.argmax(predictions, axis=1)

# Print detailed report
print("CROPCARE AI - CLASSIFICATION REPORT")
print("--------------------------------")

report = classification_report(
    test_labels,
    predicted_labels,
    labels=list(range(len(class_names))),
    target_names=class_names,
    zero_division=0
)

print(report)

# Save report
with open("results/classification_report.txt", "w") as file:
    file.write(report)

# Save confusion matrix
matrix = confusion_matrix(
    test_labels,
    predicted_labels,
    labels=list(range(len(class_names)))
)

plt.figure(figsize=(16, 14))
plt.imshow(matrix, cmap="Blues")
plt.colorbar()
plt.xticks(range(len(class_names)), class_names, rotation=90, fontsize=7)
plt.yticks(range(len(class_names)), class_names, fontsize=7)
plt.xlabel("Predicted category")
plt.ylabel("Actual category")
plt.title("CropCare AI - Confusion Matrix")
plt.tight_layout()
plt.savefig("results/confusion_matrix.png", dpi=150)
plt.close()

print("\nDetailed report saved in results/classification_report.txt")
print("Confusion matrix saved in results/confusion_matrix.png")
