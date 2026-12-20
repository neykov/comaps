"""Glyph atlas: lines of a verified page, each shown above its confirmed transcription.

Used as a visual reference while reading a new page in the same cipher (same hand, same
paper): signs that are easy to confuse (g/q, n/u/m, l/b/k, c/e/D, f/F/t) are compared
against lines whose reading is confirmed by a decipherment.

Delchev joins words, so cutting at word gaps fails (2-4 "words" per line); the atlas
shows each line in two halves instead. find_lines is unreliable on some pages, so line
centres can be given by hand.
"""
from PIL import Image, ImageDraw, ImageFont

from .segment import clean_page, find_lines


def build(image_path, labels, out_path, centers=None, width=1410, x0=0.04, x1=0.99):
    """labels: transcriptions of the lines, in order. centers: y of each line centre as a
    fraction of the page width (default: from find_lines). Returns out_path."""
    g = Image.open(image_path).convert("L")
    c = clean_page(g)
    W = g.width
    if centers is None:
        lines, _ = find_lines(g)
        ys = [(s + e) // 2 for s, e in lines]
    else:
        ys = [int(f * W) for f in centers]
    up, down = int(0.037 * W), int(0.027 * W)
    font = ImageFont.load_default(22)
    half_w = (width - 10) // 2
    rows = []
    for y, lab in zip(ys, labels):
        band = c.crop((int(x0 * W), max(0, y - up), int(x1 * W), min(c.height, y + down)))
        bw, bh = band.size
        cut = int(bw * 0.52)
        halves = [band.crop((0, 0, cut, bh)), band.crop((bw - cut, 0, bw, bh))]
        halves = [h.resize((half_w, int(bh * half_w / h.width))) for h in halves]
        r = Image.new("L", (width, max(h.height for h in halves)), 255)
        r.paste(halves[0], (0, 0)); r.paste(halves[1], (half_w + 10, 0))
        t = Image.new("L", (width, 30), 255)
        ImageDraw.Draw(t).text((6, 3), lab, fill=0, font=font)
        rows += [r, t]
    sheet = Image.new("L", (width, sum(r.height for r in rows)), 255)
    y = 0
    for r in rows:
        sheet.paste(r, (0, y)); y += r.height
    sheet.save(out_path)
    return out_path


# Verified lines 1-8 of 538 p.1 (Kyosev No. 213), key 1901_ahil; centres measured on the scan.
ATLAS_1901 = {
    "item": "538", "page": 1,
    "centers": [y / 1500 for y in (125, 215, 300, 395, 485, 570, 655, 740)],
}
