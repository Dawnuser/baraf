"""Crop a full-resolution band from a screenshot for flake review."""

import sys

from PIL import Image

src, dst, cx, cy = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
img = Image.open(src)
w, h = img.size
box = (max(0, cx - 250), max(0, cy - 250),
       min(w, cx + 250), min(h, cy + 250))
img.crop(box).save(dst)
print("CROP", dst, box)
