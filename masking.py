import io
import numpy as np
from PIL import Image

def clothing_mask(image_bytes: bytes, region: str = "torso") -> bytes:
    """
    Returns PNG mask bytes. White = regenerate, black = keep.
    region: 'torso' | 'full' | 'face'
    """
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    w, h = img.size
    m = np.zeros((h, w), dtype=np.uint8)  # 0 = keep everywhere by default

    if region == "torso":
        # clothing band: from just under chin to mid-thigh, inset sides a bit
        top    = int(h * 0.22)
        bottom = int(h * 0.78)
        left   = int(w * 0.18)
        right  = int(w * 0.82)
        m[top:bottom, left:right] = 255
        # FEATHER the mask edges so the seam is not a hard rectangle
        from PIL import ImageFilter
        mimg = Image.fromarray(m).filter(ImageFilter.GaussianBlur(radius=max(4, w // 60)))
        buf = io.BytesIO(); mimg.save(buf, format="PNG")
        return buf.getvalue()

    if region == "best":
        # torso band + a soft, slightly-narrower version to keep arms/silhouette
        return clothing_mask(image_bytes, "torso")

    if region == "face":
        # small box on the upper-center = face-protect use
        top    = int(h * 0.06)
        bottom = int(h * 0.40)
        left   = int(w * 0.30)
        right  = int(w * 0.70)
        m[top:bottom, left:right] = 255
        mimg = Image.fromarray(m)
        buf = io.BytesIO(); mimg.save(buf, format="PNG")
        return buf.getvalue()