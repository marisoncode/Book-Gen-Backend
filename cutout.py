#!/usr/bin/env python3
"""
cutout.py - remove a flat-colour background (green screen) from every image
in a folder and save transparent, tightly cropped PNGs.

Setup (once):   pip install pillow numpy
Optional:       pip install scipy     (removes stray specks and watermarks)

Use:            python cutout.py                      (reads ./raw, writes ./cutout)
                python cutout.py my_images my_output
                python cutout.py raw cutout --tolerance 60 --pad 30

The background colour is detected automatically from the image borders, so any
flat colour works (best: green or blue that is not in the character).
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

EXT = {".png", ".jpg", ".jpeg", ".webp"}


def detect_bg(a):
    """Median colour of the 8px border = the background colour."""
    edge = np.concatenate([
        a[:8].reshape(-1, 3), a[-8:].reshape(-1, 3),
        a[:, :8].reshape(-1, 3), a[:, -8:].reshape(-1, 3),
    ])
    return np.median(edge, axis=0)


def make_alpha(a, bg, tol):
    """Return (alpha 0..1, dominant channel index or None)."""
    ch = int(np.argmax(bg))
    others = [i for i in range(3) if i != ch]
    dom_bg = float(bg[ch] - max(bg[others[0]], bg[others[1]]))
    if dom_bg > 35:  # strong green/blue/red screen: key on "how much more of that colour"
        dom = a[..., ch] - np.maximum(a[..., others[0]], a[..., others[1]])
        t1 = dom_bg * (0.30 + 0.34 * tol / 100.0)
        t0 = t1 * 0.27
        alpha = 1 - np.clip((dom - t0) / (t1 - t0), 0, 1)
        return alpha, ch
    # grey/white/other flat background: key on distance from the colour
    dist = np.sqrt(((a - bg) ** 2).sum(axis=2))
    t1 = 40 + 120 * tol / 100.0
    t0 = t1 * 0.35
    return np.clip((dist - t0) / (t1 - t0), 0, 1), None


def process(path, out_dir, tol, pad, crop):
    im = Image.open(path).convert("RGB")
    a = np.asarray(im).astype(np.float32)
    bg = detect_bg(a)
    alpha, ch = make_alpha(a, bg, tol)

    # pull the edge in 1px and soften it
    al = Image.fromarray((alpha * 255).astype(np.uint8), "L")
    al = al.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.6))
    alpha = np.asarray(al).astype(np.float32) / 255.0

    # remove leftover colour tint on edge pixels (despill)
    rgb = a.copy()
    if ch is not None:
        others = [i for i in range(3) if i != ch]
        soft = Image.fromarray(((alpha < 0.99) * 255).astype(np.uint8), "L")
        near_edge = np.asarray(soft.filter(ImageFilter.MaxFilter(9))) > 0
        near_edge &= alpha > 0
        cap = (rgb[..., others[0]] + rgb[..., others[1]]) / 2 + 6
        rgb[..., ch] = np.where(near_edge, np.minimum(rgb[..., ch], cap), rgb[..., ch])

    out = np.dstack([rgb, alpha * 255]).clip(0, 255).astype(np.uint8)

    # keep only the biggest object (drops watermarks / specks) if scipy exists
    try:
        from scipy import ndimage
        mask = out[..., 3] > 40
        lab, n = ndimage.label(mask)
        if n > 1:
            sizes = ndimage.sum(mask, lab, range(1, n + 1))
            out[lab != 1 + int(np.argmax(sizes)), 3] = 0
    except ImportError:
        pass

    img = Image.fromarray(out, "RGBA")
    if crop:
        box = img.getbbox()
        if box:
            l, t, r, b = box
            img = img.crop((max(0, l - pad), max(0, t - pad),
                            min(img.width, r + pad), min(img.height, b + pad)))
    dest = out_dir / (path.stem + ".png")
    img.save(dest)
    return dest, tuple(int(x) for x in bg), img.size


def main():
    p = argparse.ArgumentParser(description="Remove flat-colour backgrounds from images.")
    p.add_argument("input", nargs="?", default="raw", help="input folder (default: raw)")
    p.add_argument("output", nargs="?", default="cutout", help="output folder (default: cutout)")
    p.add_argument("--tolerance", type=int, default=50,
                   help="0-100. Higher removes more of the background (default 50)")
    p.add_argument("--pad", type=int, default=24, help="margin around the character in px")
    p.add_argument("--no-crop", action="store_true", help="keep the original canvas size")
    args = p.parse_args()

    src, dst = Path(args.input), Path(args.output)
    if not src.is_dir():
        sys.exit(f"Input folder '{src}' not found. Create it and put your images inside.")
    dst.mkdir(parents=True, exist_ok=True)
    files = sorted(f for f in src.iterdir() if f.suffix.lower() in EXT)
    if not files:
        sys.exit(f"No images found in '{src}'.")

    ok = 0
    for f in files:
        try:
            dest, bg, size = process(f, dst, args.tolerance, args.pad, not args.no_crop)
            print(f"OK   {f.name} -> {dest.name}  size {size[0]}x{size[1]}  bg {bg}")
            ok += 1
        except Exception as e:  # keep going if one file fails
            print(f"FAIL {f.name}: {e}")
    print(f"\nDone: {ok}/{len(files)} images saved in '{dst}'.")


if __name__ == "__main__":
    main()