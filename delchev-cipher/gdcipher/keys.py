"""Cipher keys and decryption.

A key maps each cipher glyph (as transcribed) to one or more candidate plaintext letters.
Several candidates express real homophones (Delchev used e.g. two signs for "а") or
glyphs that the transcription cannot tell apart; the beam search picks the reading the
language model prefers and inserts word boundaries (Delchev ran short words together
on purpose).

Transcription conventions (see transcriptions/README.md): Latin letters as written;
F = f with a cross-bar (ƒ), Y = ɥ-like hook, W = ɯ/w-like sign, 6 = б-like loop,
B = b with a bar. "?" marks an unreadable sign.
"""
import json
import math
import re

from . import lm as lmmod

ALIASES = {"ƒ": "F", "ɥ": "Y", "ɯ": "W", "ŧ": "F"}


def load_key(path):
    k = json.load(open(path))
    k["glyphs"] = {g: (v if isinstance(v, list) else [v]) for g, v in k["glyphs"].items()}
    return k


def tokenize(cipher):
    """Cipher text -> list of glyph tokens (spaces, punctuation, line breaks and
    #-comment lines dropped). "[at]" is one uncertain sign read as either a or t."""
    cipher = "\n".join(l for l in cipher.splitlines() if not l.lstrip().startswith("#"))
    s = "".join(ALIASES.get(c, c) for c in cipher)
    out = []
    for m in re.finditer(r"\[([^\]]+)\]|.", s):
        if m.group(1):
            out.append(m.group(0))
        elif m.group(0).isalnum() or m.group(0) == "?":
            out.append(m.group(0))
    return out


def candidates(key, glyph):
    if glyph.startswith("["):
        cs = []
        for g in glyph[1:-1]:
            for c in key["glyphs"].get(g, []):
                if c not in cs:
                    cs.append(c)
        return cs or None
    if glyph in key["glyphs"]:
        return key["glyphs"][glyph]
    return None  # unknown sign


def decrypt_simple(key, cipher):
    """Deterministic: first candidate for every glyph, '·' for unknown."""
    out = []
    for g in tokenize(cipher):
        c = candidates(key, g)
        out.append(c[0] if c else "·")
    return "".join(out)


def decrypt(key, cipher, lm=None, beam=64, space_penalty=0.0, unknown="all"):
    """Beam search over candidate letters and optional word breaks.

    Returns (text_with_spaces, logprob). Unknown glyphs try every letter (unknown="all")
    or are kept as '·' (unknown="mark")."""
    lm = lm or lmmod.load()
    toks = tokenize(cipher)
    beams = [("", 0.0)]
    for g in toks:
        cands = candidates(key, g)
        if not cands:
            cands = list(lmmod.ALPHABET) if unknown == "all" else ["·"]
        prior = -math.log(len(cands)) * 0.5 if len(cands) > 1 else 0.0
        nb = {}
        for text, sc in beams:
            for ch in cands:
                for sp in (False, True):
                    if sp and (not text or text.endswith(" ")):
                        continue
                    t = text + (" " if sp else "")
                    s = sc + prior - (space_penalty if sp else 0.0)
                    if sp:
                        s += lm.logp(t[-lm.order:-1], " ")
                    # multi-letter candidates (e.g. "шт") are scored letter by letter
                    for c in ch:
                        s += lm.logp(t[-(lm.order - 1):], c) if c != "·" else -3.0
                        t += c
                    if t not in nb or nb[t] < s:
                        nb[t] = s
        beams = sorted(nb.items(), key=lambda x: -x[1])[:beam]
    text, sc = max(beams, key=lambda x: x[1] + lm.logp(x[0][-(lm.order - 1):], " "))
    return pretty(text), sc


def pretty(text):
    """Delchev's cipher spelling -> readable: шт -> щ where it is a single sound."""
    return re.sub(r"шт(?=[аеиоуъюя])", "щ", text)


def invert(key):
    inv = {}
    for g, cs in key["glyphs"].items():
        for c in cs:
            inv.setdefault(c, []).append(g)
    return inv
