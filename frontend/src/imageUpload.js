export const MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024;

export function validatePlantImage(file) {
  if (!file) return "Choose an image file.";
  if (!["image/jpeg", "image/png"].includes(file.type)) {
    return "Please select a JPG or PNG image.";
  }
  if (!Number.isFinite(file.size) || file.size <= 0) {
    return "The selected image is empty or has an invalid size.";
  }
  if (file.size > MAX_IMAGE_SIZE_BYTES) {
    return "Image size must be 10 MB or smaller.";
  }
  return "";
}
