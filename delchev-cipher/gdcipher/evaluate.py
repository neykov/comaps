"""Measure how well a transcription of a cipher text was read.

Ground truth comes from a known decipherment: the key maps each read glyph to its letter(s),
and the decrypted letters are aligned (semi-global edit distance) with the normalised
plaintext. A misread glyph shows up as a substitution, a skipped sign as a deletion, a
sign read twice (or a stroke read as a sign) as an insertion. Substitutions are turned into
a glyph confusion table (read glyph -> glyphs that would have given the right letter), which
the noisy-channel decoder (keys.decrypt_noisy) uses.
"""
import re
from collections import Counter, defaultdict

from . import lm as lmmod
from .keys import candidates, tokenize


def plain_letters(text):
    text = re.sub(r"\[\d+\]", "", text)          # footnote marks
    text = re.sub(r"\[\?\]", "", text)
    return lmmod.normalize(text, final_yer=0).replace(" ", "")


def align(key, cipher, plain):
    toks = [t for t in tokenize(cipher)]
    P = plain_letters(plain)
    C = [set(candidates(key, t) or []) for t in toks]
    n, m = len(C), len(P)
    INF = 10 ** 9
    # D[i][j]: cost of aligning toks[:i] with P[:j]; free start and end in the plaintext
    D = [[INF] * (m + 1) for _ in range(n + 1)]
    B = [[None] * (m + 1) for _ in range(n + 1)]
    for j in range(m + 1):
        D[0][j] = 0
    for i in range(1, n + 1):
        D[i][0] = i; B[i][0] = "I"
        for j in range(1, m + 1):
            sub = D[i - 1][j - 1] + (0 if P[j - 1] in C[i - 1] else 1)
            ins = D[i - 1][j] + 1          # extra read glyph
            dele = D[i][j - 1] + 1         # missed sign
            best = min(sub, ins, dele)
            D[i][j] = best
            B[i][j] = "M" if best == sub else ("I" if best == ins else "D")
    j = min(range(m + 1), key=lambda j: D[n][j])   # free end
    i, ops = n, []
    while i > 0:
        op = B[i][j]
        if op == "M":
            ops.append(("M" if P[j - 1] in C[i - 1] else "S", toks[i - 1], P[j - 1])); i -= 1; j -= 1
        elif op == "I":
            ops.append(("I", toks[i - 1], "")); i -= 1
        else:
            ops.append(("D", "", P[j - 1])); j -= 1
    return ops[::-1]


def evaluate(key, cipher, plain):
    ops = align(key, cipher, plain)
    c = Counter(o[0] for o in ops)
    true_len = c["M"] + c["S"] + c["D"]
    inv = defaultdict(list)
    for g, ls in key["glyphs"].items():
        for l in ls:
            inv[l].append(g)
    conf = Counter()
    for op, g, l in ops:
        if op == "S":
            conf[(g, "/".join(sorted(inv.get(l, ["?"]))))] += 1
    return {"signs": true_len, "correct": c["M"], "sub": c["S"], "ins": c["I"], "del": c["D"],
            "error_rate": (c["S"] + c["I"] + c["D"]) / max(1, true_len), "confusions": conf, "ops": ops}
