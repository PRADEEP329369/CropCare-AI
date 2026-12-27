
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
IMAGE_SIZE = 160
BATCH_SIZE = 16
EPOCHS = 20

TRAIN_CSV = "dataset/splits/train.csv"

os.makedirs("models", exist_ok=True)
os.makedirs("results", exist_ok=True)

print("CROPCARE AI - MOBILENETV2 TRAINING")
print("----------------------------------")

# Load dataset
train_df = pd.read_csv(TRAIN_CSV)

# Create class names and label mapping
class_names = sorted(train_df["label"].unique())

class_to_index = {
    name: index for index, name in enumerate(class_names)
}

with open("models/class_names.json", "w") as file:
    json.dump(class_names, file, indent=4)

# Stratified training and validation split
train_part, val_part = train_test_split(
    train_df,
    test_size=0.20,
    random_state=42,
    stratify=train_df["label"]
)

train_labels = train_part["label"].map(class_to_index).values
val_labels = val_part["label"].map(class_to_index).values

# Calculate class weights
class_weights = compute_class_weight(
    class_weight="balanced",
    classes=np.unique(train_labels),
    y=train_labels
)

class_weight_dict = {
    int(index): float(weight)
    for index, weight in zip(np.unique(train_labels), class_weights)
}

# Load and prepare images
def load_image(path, label):
    image = tf.io.read_file(path)
    image = tf.io.decode_jpeg(image, channels=3)
    image = tf.image.resize(image, (IMAGE_SIZE, IMAGE_SIZE))
    image = tf.cast(image, tf.float32)
    return image, label

# Create training dataset
training_ds = tf.data.Dataset.from_tensor_slices(
    (train_part["image_path"].values, train_labels)
)

training_ds = training_ds.shuffle(
    len(train_part), seed=42
).map(
    load_image, num_parallel_calls=tf.data.AUTOTUNE
)

# Create validation dataset
validation_ds = tf.data.Dataset.from_tensor_slices(
    (val_part["image_path"].values, val_labels)
)

validation_ds = validation_ds.map(
    load_image, num_parallel_calls=tf.data.AUTOTUNE
)

# Batch and prefetch datasets
training_ds = training_ds.batch(
    BATCH_SIZE
).prefetch(tf.data.AUTOTUNE)

validation_ds = validation_ds.batch(
    BATCH_SIZE
).prefetch(tf.data.AUTOTUNE)

print("\nDATASET DETAILS")
print("----------------")
print("Training images:", len(train_part))
print("Validation images:", len(val_part))
print("Number of classes:", len(class_names))

# Load pretrained MobileNetV2
base_model = tf.keras.applications.MobileNetV2(
    input_shape=(IMAGE_SIZE, IMAGE_SIZE, 3),
    include_top=False,
    weights="imagenet"
)

# Freeze pretrained layers
base_model.trainable = False

# Build transfer learning model
inputs = layers.Input(
    shape=(IMAGE_SIZE, IMAGE_SIZE, 3)
)

# Data augmentation inside the model
x = layers.RandomFlip("horizontal")(inputs)
x = layers.RandomRotation(0.08)(x)
x = layers.RandomZoom(0.10)(x)

print("\nMODEL INPUT SHAPE:", inputs.shape)
print("AUGMENTED IMAGE SHAPE:", x.shape)

# MobileNetV2 preprocessing (only once)
x = tf.keras.applications.mobilenet_v2.preprocess_input(x)

# Feature extraction
x = base_model(x, training=False)

x = layers.GlobalAveragePooling2D()(x)
x = layers.Dropout(0.3)(x)

# Output layer
outputs = layers.Dense(
    len(class_names),
    activation="softmax"
)(x)

model = models.Model(inputs, outputs)

# Compile model
model.compile(
    optimizer="adam",
    loss="sparse_categorical_crossentropy",
    metrics=["accuracy"]
)

model.summary()

# Callbacks
early_stopping = EarlyStopping(
    monitor="val_loss",
    patience=5,
    restore_best_weights=True
)

checkpoint = ModelCheckpoint(
    "models/cropcare_mobilenet_best.keras",
    monitor="val_loss",
    save_best_only=True
)

# Train model
history = model.fit(
    training_ds,
    validation_data=validation_ds,
    epochs=EPOCHS,
    class_weight=class_weight_dict,
    callbacks=[early_stopping, checkpoint]
)

# Save final model
model.save("models/cropcare_mobilenet_final.keras")

# Save training history
with open("results/mobilenet_history.json", "w") as file:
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
plt.title("CropCare AI - MobileNetV2 Accuracy")
plt.xlabel("Epoch")
plt.ylabel("Accuracy")
plt.legend()
plt.savefig("results/mobilenet_accuracy.png")
plt.close()

# Plot loss
plt.figure(figsize=(8, 5))
plt.plot(history.history["loss"], label="Training Loss")
plt.plot(history.history["val_loss"], label="Validation Loss")
plt.title("CropCare AI - MobileNetV2 Loss")
plt.xlabel("Epoch")
plt.ylabel("Loss")
plt.legend()
plt.savefig("results/mobilenet_loss.png")
plt.close()

print("\nMOBILENETV2 TRAINING COMPLETED!")
print("Best model: models/cropcare_mobilenet_best.keras")
print("Final model: models/cropcare_mobilenet_final.keras")
print("Graphs saved in results folder.")
