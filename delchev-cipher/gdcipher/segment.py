"""Cut a scanned page into text lines (horizontal ink projection) and write zoomed,
contrast-enhanced strips that are easy to read and to send to a vision model."""
import os

import numpy as np
from PIL import Image, ImageOps


def find_lines(gray):
    a = np.asarray(gray).astype(float)
    H, W = a.shape
    ink = (a < np.percentile(a, 90) - 70).astype(float)
    prof = ink[:, int(W * 0.05):int(W * 0.97)].sum(1)
    k = max(5, H // 200)
    sm = np.convolve(prof, np.ones(k) / k, mode="same")
    on = sm > sm.max() * 0.18
    lines, y = [], 0
    while y < H:
        if on[y]:
            s = y
            while y < H and on[y]:
                y += 1
            if y - s > H // 150:
                lines.append((s, y))
        y += 1
    return lines, ink


def strips(image_path, out_dir, parts=3, scale=1.6):
    """Write <out_dir>/<name>_LL.png (one image per line, its `parts` pieces stacked)."""
    os.makedirs(out_dir, exist_ok=True)
    g = Image.open(image_path).convert("L")
    lines, ink = find_lines(g)
    g = ImageOps.autocontrast(g, cutoff=1)
    H, W = ink.shape
    name = os.path.splitext(os.path.basename(image_path))[0]
    out = []
    for i, (s, e) in enumerate(lines):
        h = e - s
        s2, e2 = max(0, s - int(h * 0.45)), min(H, e + int(h * 0.45))
        xs = np.where(ink[s:e].sum(0) > 2)[0]
        if len(xs) == 0:
            continue
        L, R = max(0, xs[0] - 20), min(W, xs[-1] + 20)
        w = (R - L) // parts
        pieces = []
        for p in range(parts):
            c = g.crop((max(L, L + p * w - 50), s2, min(R, L + (p + 1) * w + 50), e2))
            pieces.append(c.resize((int(c.width * scale), int(c.height * scale)), Image.LANCZOS))
        canvas = Image.new("L", (max(c.width for c in pieces), sum(c.height + 10 for c in pieces)), 255)
        y = 0
        for c in pieces:
            canvas.paste(c, (0, y))
            y += c.height + 10
        path = os.path.join(out_dir, f"{name}_{i:02d}.png")
        canvas.save(path)
        out.append(path)
    return out
