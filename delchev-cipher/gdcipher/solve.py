"""Solve an unknown (homophonic) substitution cipher with simulated annealing.

For letters whose key is unknown. The score of a candidate key is the log-probability
of the decrypted text under a Bulgarian character 4-gram model; one glyph maps to one
letter, several glyphs may map to the same letter (homophones). Glyphs fixed by a
partial key (e.g. from a related letter) can be pinned with `fixed`.
"""
import math
import os
import random

import numpy as np

from . import lm as lmmod
from .keys import tokenize

_TAB = {}


def table(lm=None, n=4, cache="data/lm4.npy"):
    if n in _TAB:
        return _TAB[n]
    if cache and os.path.exists(cache):
        _TAB[n] = np.load(cache)
        return _TAB[n]
    lm = lm or lmmod.load()
    t = lmmod._dense(lm, n, len(lmmod.ALPHABET))
    if cache:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        np.save(cache, t)
    _TAB[n] = t
    return t


def solve(cipher, restarts=8, iters=30000, fixed=None, seed=1, tab=None, verbose=False, kl_weight=2.0):
    tab = tab if tab is not None else table()
    A = len(lmmod.ALPHABET)
    toks = [t for t in tokenize(cipher) if not t.startswith("[") and t != "?"]
    types = sorted(set(toks))
    ti = {g: i for i, g in enumerate(types)}
    C = np.array([ti[g] for g in toks])
    fixed = {ti[g]: lmmod.IDX[c] for g, c in (fixed or {}).items() if g in ti}
    free = [i for i in range(len(types)) if i not in fixed]
    # letter prior: Bulgarian unigram frequencies (from the LM's training text)
    uni = np.exp(tab.mean(axis=(0, 1, 2)))
    uni /= uni.sum()

    logu = np.log(uni)
    N = len(C)

    def score(assign):
        d = assign[C]
        lmscore = float(tab[d[:-3], d[1:-2], d[2:-1], d[3:]].sum())
        # homophonic solvers collapse onto a few frequent letters ("тата..."); penalise
        # letter frequencies that diverge from Bulgarian (KL divergence, scaled by N)
        f = np.bincount(d, minlength=A) / N
        nz = f > 0
        kl = float((f[nz] * (np.log(f[nz]) - logu[nz])).sum())
        return lmscore - kl_weight * N * kl

    rnd = random.Random(seed)
    best_key, best = None, -1e18
    for r in range(restarts):
        assign = np.array([fixed.get(i, rnd.choices(range(A), weights=uni)[0]) for i in range(len(types))])
        cur = score(assign)
        T0, T1 = 8.0, 0.2
        for it in range(iters):
            T = T0 * (T1 / T0) ** (it / iters)
            g = rnd.choice(free)
            if rnd.random() < 0.5 or len(free) < 2:
                h, old = None, assign[g]
                assign[g] = rnd.choices(range(A), weights=uni)[0]
            else:  # swap the letters of two glyphs
                h = rnd.choice(free)
                assign[g], assign[h] = assign[h], assign[g]
            s = score(assign)
            if s >= cur or rnd.random() < math.exp((s - cur) / T):
                cur = s
            elif h is None:
                assign[g] = old
            else:
                assign[g], assign[h] = assign[h], assign[g]
        if verbose:
            print(f"restart {r}: {cur:.1f}")
        if cur > best:
            best, best_key = cur, assign.copy()
    key = {types[i]: lmmod.ALPHABET[best_key[i]] for i in range(len(types))}
    text = "".join(key[g] for g in toks)
    return {"key": key, "text": text, "score": best / max(1, len(toks))}
