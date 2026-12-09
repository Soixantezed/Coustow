#!/usr/bin/env python3
"""Logo sur fond blanc -> PNG détouré avec contour blanc façon sticker (lisible sur fond sombre).
Usage : logo_sticker.py logo.png sortie.png"""
import sys
from PIL import Image, ImageFilter, ImageChops, ImageDraw
src, out = sys.argv[1], sys.argv[2]
im0 = Image.open(src).convert("RGB")
pad = int(max(im0.size) * 0.06)
im = Image.new("RGB", (im0.width + 2 * pad, im0.height + 2 * pad), "white"); im.paste(im0, (pad, pad))
W, H = im.size
# pixels du logo = suffisamment éloignés du blanc
inv = ImageChops.invert(im)
dist = inv.convert("L").point(lambda v: 255 if v > 30 else 0)
dist = ImageChops.lighter(dist, ImageChops.invert(im).split()[2].point(lambda v: 255 if v > 30 else 0))
R = int(W * 0.018)  # épaisseur du contour blanc
small = dist.resize((W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(R / 4))
shape = small.point(lambda v: 255 if v > 6 else 0)
# remplir les trous (intérieur fermé)
ff = shape.copy(); ImageDraw.floodfill(ff, (0, 0), 128)
shape = ff.point(lambda v: 0 if v == 128 else 255)
shape = shape.filter(ImageFilter.GaussianBlur(2)).point(lambda v: 255 if v > 127 else 0)
shape = shape.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.5))
logo = im.convert("RGBA"); logo.putalpha(shape)
logo = logo.crop(shape.getbbox())
logo.save(out)
prev = Image.new("RGBA", logo.size, (20, 20, 20, 255)); prev.alpha_composite(logo); prev.convert("RGB").resize((logo.width * 600 // logo.height, 600)).save(out + ".jpg")
print(logo.size)
