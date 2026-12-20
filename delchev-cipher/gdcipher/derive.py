"""Derive a substitution key from a ciphered letter whose decipherment is known.

The published decipherments (Kyosev 1967, archive typescripts) are in modern spelling
and drop/merge words, and our glyph transcription has reading errors, so the two
sequences are aligned with an iterated (Viterbi-EM) Needleman–Wunsch alignment:

1. initial glyph->letter statistics from co-occurrence inside a diagonal band;
2. align with match score log P(letter|glyph) and gap penalties;
3. re-estimate P(letter|glyph) from the aligned pairs; repeat.
"""
import math
import re
from collections import Counter, defaultdict

from .keys import tokenize
from .lm import normalize


def plain_letters(text):
    text = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
    return list(normalize(text, final_yer=0).replace(" ", ""))


def _band_init(C, P, width=10):
    cnt = defaultdict(Counter)
    r = len(P) / max(1, len(C))
    for i, g in enumerate(C):
        c = i * r
        for j in range(max(0, int(c - width)), min(len(P), int(c + width) + 1)):
            cnt[g][P[j]] += math.exp(-((j - c) ** 2) / (2 * (width / 2) ** 2))
    return cnt


def _probs(cnt, letters, alpha=0.05):
    pr = {}
    for g, c in cnt.items():
        tot = sum(c.values()) + alpha * len(letters)
        pr[g] = {l: math.log((c.get(l, 0) + alpha) / tot) for l in letters}
    return pr


def align(C, P, pr, gap_c=-6.0, gap_p=-6.0, band=None):
    n, m = len(C), len(P)
    band = band or max(60, abs(n - m) + 40)
    NEG = -1e18
    S = [[NEG] * (m + 1) for _ in range(n + 1)]
    B = [[0] * (m + 1) for _ in range(n + 1)]
    S[0][0] = 0.0
    r = m / max(1, n)
    for i in range(n + 1):
        c = i * r
        lo, hi = max(0, int(c - band)), min(m, int(c + band))
        for j in range(lo, hi + 1):
            if i == 0 and j == 0:
                continue
            best, arg = NEG, 0
            if i > 0 and j > 0 and S[i - 1][j - 1] > NEG:
                v = S[i - 1][j - 1] + pr.get(C[i - 1], {}).get(P[j - 1], -12.0)
                if v > best:
                    best, arg = v, 1
            if i > 0 and S[i - 1][j] > NEG and S[i - 1][j] + gap_c > best:
                best, arg = S[i - 1][j] + gap_c, 2      # glyph without letter
            if j > 0 and S[i][j - 1] > NEG and S[i][j - 1] + gap_p > best:
                best, arg = S[i][j - 1] + gap_p, 3      # letter without glyph
            S[i][j], B[i][j] = best, arg
    pairs, i, j = [], n, m
    while i > 0 or j > 0:
        a = B[i][j]
        if a == 1:
            pairs.append((C[i - 1], P[j - 1])); i -= 1; j -= 1
        elif a == 2:
            pairs.append((C[i - 1], None)); i -= 1
        else:
            pairs.append((None, P[j - 1])); j -= 1
    return pairs[::-1], S[n][m]


def derive(cipher_text, plain_text, iters=8, min_share=0.2, min_count=2):
    C = tokenize(cipher_text)
    P = plain_letters(plain_text)
    letters = sorted(set(P))
    cnt = _band_init(C, P)
    for _ in range(iters):
        pr = _probs(cnt, letters)
        pairs, score = align(C, P, pr)
        cnt = defaultdict(Counter)
        for g, l in pairs:
            if g and l:
                cnt[g][l] += 1
    glyphs = {}
    stats = {}
    for g, c in sorted(cnt.items()):
        tot = sum(c.values())
        keep = [l for l, k in c.most_common() if k / tot >= min_share and k >= min_count]
        if keep:
            glyphs[g] = keep
        stats[g] = dict(c.most_common(4))
    matched = sum(1 for g, l in pairs if g and l and l in glyphs.get(g, []))
    return {"glyphs": glyphs, "stats": stats, "pairs": pairs,
            "agreement": matched / max(1, len(P))}
