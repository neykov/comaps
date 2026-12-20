"""Tools for reading and deciphering the encrypted letters of Gotse Delchev.

Pipeline: fetch scans (gd.archives.bg, IIIF) -> segment lines -> transcribe glyphs
(manually or AI-assisted) -> derive a key from a letter with known plaintext ->
decrypt undeciphered letters (beam search with a Bulgarian character LM) or, if no
key is known, solve the substitution with simulated annealing.
"""
