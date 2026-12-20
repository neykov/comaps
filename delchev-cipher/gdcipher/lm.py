"""Character n-gram language model of Bulgarian in Delchev's (cipher) orthography.

Training text: Kyosev's edition of Delchev's letters (modern spelling). It is mapped to
the spelling Delchev used inside his ciphers: щ is written as ш+т, ѣ as е, and the
final ъ of the old orthography is optional (inserted at random in half of the cases).
"""
import glob
import math
import os
import random
import re
from collections import defaultdict

import numpy as np

ALPHABET = "абвгдежзийклмнопрстуфхцчшъьюя"   # щ -> шт ; ѣ -> е ; ѫ -> ъ
IDX = {c: i for i, c in enumerate(ALPHABET)}
CONSONANTS = set("бвгджзйклмнпрстфхцчш")


def normalize(text, final_yer=0.5, seed=0):
    rnd = random.Random(seed)
    t = text.lower().replace("ѣ", "е").replace("ѫ", "ъ").replace("щ", "шт").replace("ѝ", "и")
    words = re.findall(r"[а-я]+", t)
    out = []
    for w in words:
        if final_yer and w[-1] in CONSONANTS and rnd.random() < final_yer:
            w += "ъ"
        out.append(w)
    return " ".join(out)


def training_text(kyosev_dir):
    parts = [open(p).read() for p in sorted(glob.glob(os.path.join(kyosev_dir, "*.txt")))]
    if not parts:
        raise FileNotFoundError(f"no training text in {kyosev_dir}; run `python -m gdcipher fetch-lm`")
    return normalize("\n".join(parts))


class CharLM:
    """Interpolated Witten-Bell character n-gram model. Symbols: ALPHABET + ' '."""

    def __init__(self, text, order=5):
        self.order = order
        self.sym = ALPHABET + " "
        self.counts = [defaultdict(lambda: defaultdict(int)) for _ in range(order)]
        t = " " + text + " "
        for n in range(order):
            for i in range(n, len(t)):
                self.counts[n][t[i - n:i]][t[i]] += 1
        self.tot = [{h: sum(d.values()) for h, d in c.items()} for c in self.counts]
        self.typ = [{h: len(d) for h, d in c.items()} for c in self.counts]
        self._cache = {}

    def logp(self, hist, ch):
        hist = hist[-(self.order - 1):] if self.order > 1 else ""
        key = (hist, ch)
        if key in self._cache:
            return self._cache[key]
        p = 1.0 / len(self.sym)
        for n in range(0, len(hist) + 1):
            h = hist[len(hist) - n:] if n else ""
            tot = self.tot[n].get(h)
            if not tot:
                break
            typ = self.typ[n][h]
            lam = tot / (tot + typ)
            p = lam * self.counts[n][h].get(ch, 0) / tot + (1 - lam) * p
        lp = math.log(p)
        self._cache[key] = lp
        return lp

    def score(self, s):
        s = " " + s
        return sum(self.logp(s[max(0, i - self.order + 1):i], s[i]) for i in range(1, len(s)))

    def ngram_table(self, n=4):
        """Dense log-prob table P(c_n | c_1..c_{n-1}) over ALPHABET without spaces (for the solver)."""
        A = len(ALPHABET)
        nospace = CharLM.__new__(CharLM)
        return _dense(self, n, A)


def _dense(lm, n, A):
    # Re-estimate on the space-free text implied by the counts is overkill; instead query
    # the spaced model with contexts that contain no space (word-internal + cross-word
    # transitions are both seen because Delchev merges short words).
    tab = np.empty((A,) * n, dtype=np.float32)
    it = np.ndindex(*(A,) * (n - 1))
    for ctx in it:
        h = "".join(ALPHABET[i] for i in ctx)
        row = np.array([math.exp(lm.logp(h, c)) for c in ALPHABET], dtype=np.float64)
        # probability mass of a space after h is redistributed: P(c|h) + P(' '|h) P(c|' ')
        ps = math.exp(lm.logp(h, " "))
        row += ps * np.array([math.exp(lm.logp(h + " ", c)) for c in ALPHABET])
        row /= row.sum()
        tab[ctx] = np.log(row)
    return tab


_LM = None


def load(kyosev_dir="data/kyosev", order=5):
    global _LM
    if _LM is None:
        _LM = CharLM(training_text(kyosev_dir), order)
    return _LM
