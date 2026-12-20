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


def clean_page(gray, margin=50):
    """Drop the paper texture and the printed squared/ruled grid, keep the ink.

    The grid and the paper are lighter than the ink (on these scans the grid sits
    ~20-40 grey levels below the paper, the ink 90-140 below), so everything lighter than
    paper - margin becomes white and the ink is stretched to full contrast."""
    a = np.asarray(gray).astype(float)
    paper = np.median(a)
    ink = np.percentile(a, 1)
    cut = paper - margin
    b = np.clip((a - ink) / max(1.0, cut - ink), 0, 1) ** 0.8 * 255
    return Image.fromarray(b.astype(np.uint8))


def cut_points(band, L, R, parts):
    """Split [L, R) into `parts` pieces without overlap, each cut at the emptiest column
    near the even split. Overlapping pieces made readers read the glyphs at the seams
    twice in the blind test of 576, so pieces never overlap."""
    col = band.sum(0).astype(float)
    w = (R - L) / parts
    cuts = [L]
    for p in range(1, parts):
        m = int(L + p * w)
        lo, hi = max(cuts[-1] + 1, m - int(w * 0.2)), min(R - 1, m + int(w * 0.2))
        cuts.append(lo + int(np.argmin(col[lo:hi])) if hi > lo else m)
    cuts.append(R)
    return cuts


def strips(image_path, out_dir, parts=3, scale=1.6, clean=True):
    """Write <out_dir>/<name>_LL.png (one image per line, its `parts` pieces stacked).
    clean=True removes paper and grid (clean_page) before cutting."""
    os.makedirs(out_dir, exist_ok=True)
    g = Image.open(image_path).convert("L")
    lines, ink = find_lines(g)
    g = clean_page(g) if clean else ImageOps.autocontrast(g, cutoff=1)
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
        cuts = cut_points(ink[s:e], L, R, parts)
        pieces = []
        for a, b in zip(cuts, cuts[1:]):
            c = g.crop((a, s2, b, e2))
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
