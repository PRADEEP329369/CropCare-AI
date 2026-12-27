
import os
import json
import pandas as pd
import numpy as np
import tensorflow as tf
import matplotlib.pyplot as plt

from sklearn.model_selection import train_test_split
from sklearn.utils.class_weight import compute_class_weight
from tensorflow.keras import layers, models
from tensorflow.keras.callbacks import EarlyStopping, ModelCheckpoint

# Project settings
IMAGE_SIZE = 128
BATCH_SIZE = 16
EPOCHS = 30

TRAIN_CSV = "dataset/splits/train.csv"
TEST_CSV = "dataset/splits/test.csv"

MODEL_DIR = "models"
RESULT_DIR = "results"

os.makedirs(MODEL_DIR, exist_ok=True)
os.makedirs(RESULT_DIR, exist_ok=True)

print("CROPCARE AI - IMPROVED CNN TRAINING")
print("-----------------------------------")

# Load training and testing CSV files
train_df = pd.read_csv(TRAIN_CSV)
test_df = pd.read_csv(TEST_CSV)

# Create a consistent label mapping
class_names = sorted(train_df["label"].unique())

class_to_index = {
    name: index for index, name in enumerate(class_names)
}

with open("models/class_names.json", "w") as file:
    json.dump(class_names, file, indent=4)

# Split training data into training and validation sets
train_part, val_part = train_test_split(
    train_df,
    test_size=0.20,
    random_state=42,
    stratify=train_df["label"]
)

# Convert labels into numbers
train_labels = train_part["label"].map(class_to_index).values
val_labels = val_part["label"].map(class_to_index).values
test_labels = test_df["label"].map(class_to_index).values

# Calculate class weights using training data only
class_weights = compute_class_weight(
    class_weight="balanced",
    classes=np.unique(train_labels),
    y=train_labels
)

class_weight_dict = {
    int(index): float(weight)
    for index, weight in zip(np.unique(train_labels), class_weights)
}

print("\nClass weights calculated successfully.")

# Load and prepare images
def load_image(path, label):
    image = tf.io.read_file(path)
    image = tf.io.decode_jpeg(image, channels=3)
    image = tf.image.resize(image, (IMAGE_SIZE, IMAGE_SIZE))
    image = tf.cast(image, tf.float32) / 255.0
    return image, label

# Create TensorFlow datasets
training_ds = tf.data.Dataset.from_tensor_slices(
    (train_part["image_path"].values, train_labels)
)

validation_ds = tf.data.Dataset.from_tensor_slices(
    (val_part["image_path"].values, val_labels)
)

test_ds = tf.data.Dataset.from_tensor_slices(
    (test_df["image_path"].values, test_labels)
)

# Shuffle training images and load them
training_ds = training_ds.shuffle(
    len(train_part), seed=42
).map(
    load_image, num_parallel_calls=tf.data.AUTOTUNE
)

# Apply image augmentation only to training data
data_augmentation = tf.keras.Sequential([
    layers.RandomFlip("horizontal"),
    layers.RandomRotation(0.08),
    layers.RandomZoom(0.10)
])

def augment_image(image, label):
    image = data_augmentation(image, training=True)
    return image, label

training_ds = training_ds.map(
    augment_image,
    num_parallel_calls=tf.data.AUTOTUNE
)

# Batch and prefetch datasets
training_ds = training_ds.batch(BATCH_SIZE).prefetch(
    tf.data.AUTOTUNE
)

validation_ds = validation_ds.map(
    load_image, num_parallel_calls=tf.data.AUTOTUNE
).batch(BATCH_SIZE).prefetch(tf.data.AUTOTUNE)

test_ds = test_ds.map(
    load_image, num_parallel_calls=tf.data.AUTOTUNE
).batch(BATCH_SIZE).prefetch(tf.data.AUTOTUNE)

print("\nDATASET DETAILS")
print("----------------")
print("Training images:", len(train_part))
print("Validation images:", len(val_part))
print("Testing images:", len(test_df))
print("Number of classes:", len(class_names))

# Build CNN model
model = models.Sequential([
    layers.Input(shape=(IMAGE_SIZE, IMAGE_SIZE, 3)),

    layers.Conv2D(32, (3, 3), activation="relu"),
    layers.MaxPooling2D(2, 2),

    layers.Conv2D(64, (3, 3), activation="relu"),
    layers.MaxPooling2D(2, 2),

    layers.Conv2D(128, (3, 3), activation="relu"),
    layers.MaxPooling2D(2, 2),

    layers.Flatten(),

    layers.Dense(128, activation="relu"),
    layers.Dropout(0.5),

    layers.Dense(len(class_names), activation="softmax")
])

# Configure model
model.compile(
    optimizer="adam",
    loss="sparse_categorical_crossentropy",
    metrics=["accuracy"]
)

model.summary()

# Stop training when validation loss stops improving
early_stopping = EarlyStopping(
    monitor="val_loss",
    patience=6,
    restore_best_weights=True
)

checkpoint = ModelCheckpoint(
    "models/cropcare_best.keras",
    monitor="val_loss",
    save_best_only=True
)

# Train the model
history = model.fit(
    training_ds,
    validation_data=validation_ds,
    epochs=EPOCHS,
    class_weight=class_weight_dict,
    callbacks=[early_stopping, checkpoint]
)

# Save the final model
model.save("models/cropcare_final.keras")

# Save training history
with open("results/training_history.json", "w") as file:
    json.dump(
        {
            key: [float(value) for value in values]
            for key, values in history.history.items()
        },
        file,
        indent=4
    )

# Plot accuracy
plt.figure(figsize=(8, 5))
plt.plot(history.history["accuracy"], label="Training Accuracy")
plt.plot(history.history["val_accuracy"], label="Validation Accuracy")
plt.title("CropCare AI - Model Accuracy")
plt.xlabel("Epoch")
plt.ylabel("Accuracy")
plt.legend()
plt.savefig("results/accuracy.png")
plt.close()

# Plot loss
plt.figure(figsize=(8, 5))
plt.plot(history.history["loss"], label="Training Loss")
plt.plot(history.history["val_loss"], label="Validation Loss")
plt.title("CropCare AI - Model Loss")
plt.xlabel("Epoch")
plt.ylabel("Loss")
plt.legend()
plt.savefig("results/loss.png")
plt.close()

print("\nTRAINING COMPLETED!")
print("Best model:", "models/cropcare_best.keras")
print("Final model:", "models/cropcare_final.keras")
print("Graphs saved in:", RESULT_DIR)
print("\nNext, evaluate the best model on the test dataset.")
