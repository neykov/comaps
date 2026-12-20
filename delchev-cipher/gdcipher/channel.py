"""Noisy-channel decryption: read glyphs are treated as noisy observations of the signs
actually written.

A transcription of Delchev's cursive confuses signs that look alike (c/e, n/u/m, r/v,
f/F/t, q/g, a/o, ...). Instead of trusting each read glyph, the decoder lets every read
glyph r stand for any written glyph t with probability P(r | t) and lets the language
model choose. P(r | t) comes from a visual-similarity prior (VISUAL) plus confusion counts
measured against known decipherments (evaluate.py). The decoder may also drop a read
glyph (a stroke taken for a sign).
"""
import math
from collections import Counter, defaultdict

from . import lm as lmmod
from .keys import candidates, pretty, tokenize

# pairs of transcription glyphs that look alike in Delchev's hand
VISUAL = ["ce", "cD", "eD", "nu", "nm", "um", "mw", "rv", "rs", "fF", "Ft", "ft", "qg", "qy",
          "ao", "au", "ou", "lb", "lk", "bk", "hk", "ij", "jy", "zx", "pE", "dD", "ad", "oe",
          "Yy", "YW", "Ww", "EÉ"]


class Channel:
    def __init__(self, p_correct=0.94, p_drop=0.012, counts=None):
        self.p_correct, self.p_drop = p_correct, p_drop
        self.sim = defaultdict(Counter)
        for a, b in VISUAL:
            self.sim[a][b] += 1; self.sim[b][a] += 1
        for (r, ts), n in (counts or {}).items():
            for t in ts.split("/"):
                if t != "?" and t != r:
                    self.sim[r][t] += 2 * n

    def alternatives(self, r):
        """[(written glyph, log P)] for read glyph r."""
        out = [(r, math.log(self.p_correct))]
        tot = sum(self.sim[r].values())
        if tot:
            rest = 1 - self.p_correct - self.p_drop
            for t, n in self.sim[r].items():
                out.append((t, math.log(rest * n / tot)))
        return out


def decrypt_noisy(key, cipher, lm, channel=None, beam=128, other=-7.0):
    """Beam search over (written glyph -> letter, word breaks). Unknown read glyphs and
    glyphs outside the key may stand for any letter at cost `other`."""
    channel = channel or Channel()
    toks = tokenize(cipher)
    beams = [("", 0.0)]
    drop = math.log(channel.p_drop)
    for g in toks:
        opts = {}
        alts = channel.alternatives(g) if not g.startswith("[") else [(g, 0.0)]
        for t, lp in alts:
            cs = candidates(key, t)
            if not cs:
                continue
            hp = -math.log(len(cs)) * 0.5 if len(cs) > 1 else 0.0
            for c in cs:
                opts[c] = max(opts.get(c, -1e9), lp + hp)
        if not opts or g == "?":
            for c in lmmod.ALPHABET:
                opts.setdefault(c, other)
        nb = {}
        for text, sc in beams:
            # the read glyph may be spurious
            if nb.get(text, -1e18) < sc + drop:
                nb[text] = sc + drop
            for ch, lp in opts.items():
                for sp in (False, True):
                    if sp and (not text or text.endswith(" ")):
                        continue
                    t = text + (" " if sp else "")
                    s = sc + lp
                    if sp:
                        s += lm.logp(t[-lm.order:-1], " ")
                    for c in ch:
                        s += lm.logp(t[-(lm.order - 1):], c)
                        t += c
                    if nb.get(t, -1e18) < s:
                        nb[t] = s
        beams = sorted(nb.items(), key=lambda x: -x[1])[:beam]
    text, sc = max(beams, key=lambda x: x[1] + lm.logp(x[0][-(lm.order - 1):], " "))
    return pretty(text), sc
