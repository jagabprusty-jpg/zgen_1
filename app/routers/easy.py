import easyocr
from PIL import Image
import numpy as np

# Load image
image_path = "img.jpg"
img = Image.open(image_path).convert("RGB")

# Initialize reader (set gpu=True if you have a compatible CUDA GPU)
reader = easyocr.Reader(["en"], gpu=False)

# Run OCR; detail=1 returns (bbox, text, confidence)
results = reader.readtext(np.array(img), detail=1)

# Sort roughly top-to-bottom by top-left y coordinate
results.sort(key=lambda item: item[0][0][1])

for bbox, text, conf in results:
    if conf >= 0.3:  # adjust threshold based on your images
        print(f"[{conf:.2f}] {text}")