import cv2
import numpy as np
from PIL import Image, ImageFilter
import io

def face_box(image_bytes):
    """Returns the largest face bounding box (x, y, w, h) or None."""
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        return None

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    faces = face_cascade.detectMultiScale(gray, 1.1, 4)

    if len(faces) == 0:
        return None

    # Return the largest face found
    return max(faces, key=lambda f: f[2] * f[3])

def build_mask(image_bytes, face_rect=None):
    """
    Creates a feathered PNG mask.
    White (255) = Area to change.
    Black (0) = Area to keep (Face and protected skin).
    """
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    h, w = img.shape[:2]

    # Start with a white mask (everything = change)
    mask = np.full((h, w), 255, dtype=np.uint8)

    if face_rect is not None:
        x, y, fw, fh = face_rect
        
        # 1. Protect the face (Force Black)
        # We add a small padding to the face box to ensure edges are covered
        pad = 10
        f_x, f_y = max(0, x-pad), max(0, y-pad)
        f_w, f_h = min(w-f_x, fw+2*pad), min(h-f_y, fh+2*pad)
        cv2.rectangle(mask, (f_x, f_y), (f_x + f_w, f_y + f_h), 0, -1)

        # 2. Body Silhouette Protection (Manual Inset Logic)
        # Based on your spec: protect wide central strips or tight width insets
        # This is a simplified 'lock'—for a real body cutout, we'd need segmentation
        # Here we protect the central vertical axis of the body roughly.
        center_x = w // 2
        protected_width = int(w * 0.15) # 15% central column protection
        cv2.rectangle(mask, (center_x - protected_width, 0), (center_x + protected_width, h), 0, -1)

    # Convert to PIL for feathering/blurring
    mask_pil = Image.fromarray(mask).convert("L")
    mask_pil = mask_pil.filter(ImageFilter.GaussianBlur(radius=15))
    
    # Save to bytes
    byte_arr = io.BytesIO()
    mask_pil.save(byte_arr, format='PNG')
    return byte_arr.getvalue()
