
import os
import json
import pandas as pd
import numpy as np
import tensorflow as tf
import matplotlib.pyplot as plt

from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix
)

IMAGE_SIZE = 160
BATCH_SIZE = 16

TEST_CSV = "dataset/splits/test.csv"
MODEL_PATH = "models/cropcare_mobilenet_best.keras"

os.makedirs("results", exist_ok=True)

print("CROPCARE AI - MOBILENETV2 EVALUATION")
print("------------------------------------")

# Load test dataset
test_df = pd.read_csv(TEST_CSV)

# Load class names
with open("models/class_names.json", "r") as file:
    class_names = json.load(file)

class_to_index = {
    name: index for index, name in enumerate(class_names)
}

# Convert actual labels into numbers
y_true = test_df["label"].map(class_to_index).values

# Load trained model
model = tf.keras.models.load_model(
    MODEL_PATH,
    compile=False
)

# Load and resize test images
def load_image(path):
    image = tf.io.read_file(path)
    image = tf.io.decode_jpeg(image, channels=3)
    image = tf.image.resize(image, (IMAGE_SIZE, IMAGE_SIZE))
    image = tf.cast(image, tf.float32)
    return image

# Create test dataset
test_ds = tf.data.Dataset.from_tensor_slices(
    test_df["image_path"].values
)

test_ds = test_ds.map(
    load_image,
    num_parallel_calls=tf.data.AUTOTUNE
)

test_ds = test_ds.batch(BATCH_SIZE).prefetch(
    tf.data.AUTOTUNE
)

# Predict test images
predictions = model.predict(test_ds)

y_pred = np.argmax(predictions, axis=1)

# Calculate accuracy
accuracy = accuracy_score(y_true, y_pred)

print("\nTEST RESULTS")
print("------------")
print("Total test images:", len(test_df))
print("Test accuracy:", round(accuracy * 100, 2), "%")

# Classification report
report = classification_report(
    y_true,
    y_pred,
    labels=list(range(len(class_names))),
    target_names=class_names,
    zero_division=0
)

print("\nCLASSIFICATION REPORT")
print("---------------------")
print(report)

# Save classification report
with open("results/mobilenet_classification_report.txt", "w") as file:
    file.write("MobileNetV2 Classification Report\n\n")
    file.write(f"Test accuracy: {accuracy * 100:.2f}%\n\n")
    file.write(report)

# Confusion matrix
cm = confusion_matrix(
    y_true,
    y_pred,
    labels=list(range(len(class_names)))
)

plt.figure(figsize=(18, 15))
plt.imshow(cm, interpolation="nearest", cmap="Blues")
plt.title("CropCare AI - MobileNetV2 Confusion Matrix")
plt.colorbar()

plt.xticks(
    np.arange(len(class_names)),
    class_names,
    rotation=90,
    fontsize=6
)

plt.yticks(
    np.arange(len(class_names)),
    class_names,
    fontsize=6
)

plt.xlabel("Predicted Label")
plt.ylabel("Actual Label")
plt.tight_layout()

plt.savefig(
    "results/mobilenet_confusion_matrix.png",
    dpi=200
)

plt.close()

print("\nEVALUATION COMPLETED!")
print("Classification report saved.")
print("Confusion matrix saved.")
