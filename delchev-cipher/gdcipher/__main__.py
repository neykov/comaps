"""Command line: python -m gdcipher <command> ...

  catalog [--out data]                 crawl gd.archives.bg -> data/catalog.json
  scans [--all]                        download scans of the ciphered items -> data/scans/
  status                               list ciphered items, mark which have a typed decipherment
  fetch-lm                             download Kyosev's edition (LM training text) -> data/kyosev/
  segment IMAGE [OUTDIR]               cut a page into zoomed line strips
  transcribe STRIP... [--key K]        AI-assisted glyph reading of line strips (Claude)
  derive CIPHER PLAIN [-o KEY]         derive a key from a letter with known plaintext
  decrypt KEY CIPHER [--beam N]        decrypt a transcription with a key
  solve CIPHER [--fixed KEY]           break an unknown key (simulated annealing)
"""
import argparse
import json
import os
import sys

from . import fetch


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gdcipher", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("catalog"); s.add_argument("--out", default="data")
    s = sub.add_parser("scans"); s.add_argument("--all", action="store_true"); s.add_argument("--data", default="data")
    s = sub.add_parser("status"); s.add_argument("--data", default="data")
    s = sub.add_parser("fetch-lm"); s.add_argument("--data", default="data")
    s = sub.add_parser("segment"); s.add_argument("image"); s.add_argument("outdir", nargs="?", default="data/strips")
    s.add_argument("--parts", type=int, default=3)
    s = sub.add_parser("transcribe"); s.add_argument("strips", nargs="+"); s.add_argument("--key")
    s = sub.add_parser("derive"); s.add_argument("cipher"); s.add_argument("plain"); s.add_argument("-o", "--out")
    s = sub.add_parser("decrypt"); s.add_argument("key"); s.add_argument("cipher"); s.add_argument("--beam", type=int, default=200)
    s.add_argument("--simple", action="store_true", help="first candidate per glyph, no language model")
    s = sub.add_parser("solve"); s.add_argument("cipher"); s.add_argument("--fixed")
    s.add_argument("--restarts", type=int, default=24); s.add_argument("--iters", type=int, default=40000)
    a = ap.parse_args(argv)

    if a.cmd == "catalog":
        items = fetch.catalog(os.path.join(a.out, "catalog.json"))
        print(f"{len(items)} items, {sum(x['ciphered'] for x in items)} ciphered")
    elif a.cmd == "scans":
        items = json.load(open(os.path.join(a.data, "catalog.json")))
        n = fetch.download_scans(items, os.path.join(a.data, "scans"), only_ciphered=not a.all)
        print(f"{n} images in {a.data}/scans")
    elif a.cmd == "status":
        items = json.load(open(os.path.join(a.data, "catalog.json")))
        for x in items:
            if x["ciphered"]:
                mark = "дешифр. препис" if x["has_typed_transcript"] else "само шифър    "
                print(f"{x['id']:4d}  {mark}  {x['meta'].get('Дата','').strip():22s} {len(x['images'])} стр.  {x['label'][:90]}")
    elif a.cmd == "fetch-lm":
        fetch.kyosev_text(os.path.join(a.data, "kyosev"))
    elif a.cmd == "segment":
        from .segment import strips
        for p in strips(a.image, a.outdir, a.parts):
            print(p)
    elif a.cmd == "transcribe":
        from .transcribe import transcribe_page
        from .keys import load_key
        hint = load_key(a.key)["glyphs"].keys() if a.key else None
        for line in transcribe_page(a.strips, hint):
            print(line)
    elif a.cmd == "derive":
        from .derive import derive
        r = derive(open(a.cipher).read(), open(a.plain).read())
        print(f"agreement with the plaintext: {r['agreement']:.1%}", file=sys.stderr)
        for g, v in sorted(r["glyphs"].items()):
            print(f"  {g} -> {'/'.join(v)}   {r['stats'][g]}", file=sys.stderr)
        key = {"name": os.path.basename(a.cipher), "source": f"derive {a.cipher} {a.plain}", "glyphs": r["glyphs"]}
        out = json.dumps(key, ensure_ascii=False, indent=1)
        if a.out:
            open(a.out, "w").write(out)
        else:
            print(out)
    elif a.cmd == "decrypt":
        from .keys import load_key, decrypt, decrypt_simple
        key, text = load_key(a.key), open(a.cipher).read()
        if a.simple:
            print(decrypt_simple(key, text))
        else:
            out, sc = decrypt(key, text, beam=a.beam)
            print(out)
    elif a.cmd == "solve":
        from .solve import solve
        from .keys import load_key, decrypt
        fixed = None
        if a.fixed:
            fixed = {g: v[0] for g, v in load_key(a.fixed)["glyphs"].items()}
        r = solve(open(a.cipher).read(), restarts=a.restarts, iters=a.iters, fixed=fixed)
        key = {"name": "solved", "glyphs": {g: [c] for g, c in r["key"].items()}}
        print(json.dumps(key, ensure_ascii=False))
        print(decrypt(key, open(a.cipher).read())[0])


if __name__ == "__main__":
    main()
