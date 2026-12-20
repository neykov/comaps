"""Download the catalogue and scans of gd.archives.bg and Kyosev's edition (for the LM).

gd.archives.bg is an Omeka site of the Bulgarian State Agency "Archives". Every item
has an IIIF manifest at /iiif/<id>/manifest; images are served by an IIIF image server.
"""
import concurrent.futures as cf
import html
import json
import os
import re
import sys
import urllib.request

BASE = "https://gd.archives.bg"
KYOSEV = "https://macedonia.kroraina.com/gd2/"
KYOSEV_CHAPTERS = ["gd_predgovor"] + [f"gd_{i}" for i in range(1, 13)]
UA = {"User-Agent": "gdcipher/1.0 (research script)"}


def _get(url, binary=False, tries=3):
    err = None
    for _ in range(tries):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()
            return data if binary else data.decode("utf8")
        except Exception as e:  # network hiccups
            err = e
    raise err


def item_ids():
    ids, page = set(), 1
    while True:
        t = _get(f"{BASE}/items/browse?page={page}&per_page=100")
        found = {int(x) for x in re.findall(r"/items/show/(\d+)", t)}
        if not found - ids:
            return sorted(ids)
        ids |= found
        page += 1


def manifest(i):
    m = json.loads(_get(f"{BASE}/iiif/{i}/manifest"))
    meta = {d["label"]: d["value"] for d in m.get("metadata", [])}
    images = []
    for c in m.get("sequences", [{}])[0].get("canvases", []):
        r = c["images"][0]["resource"]
        images.append({"w": c["width"], "h": c["height"], "service": r.get("service", {}).get("@id")})
    t = meta.get("Тип", "")
    label = m.get("label") or ""
    ciphered = "шифр" in (label + json.dumps(meta, ensure_ascii=False)).lower()
    return {"id": i, "url": f"{BASE}/items/show/{i}", "label": label, "meta": meta, "images": images,
            "ciphered": ciphered,
            # a typed transcription ("Препис, машинопис") means the archive has a decipherment
            "has_typed_transcript": "Препис" in t}


def catalog(out_path, workers=8):
    ids = item_ids()
    with cf.ThreadPoolExecutor(workers) as ex:
        items = list(ex.map(manifest, ids))
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    json.dump(items, open(out_path, "w"), ensure_ascii=False, indent=1)
    return items


def download_scans(items, out_dir, only_ciphered=True, workers=6):
    os.makedirs(out_dir, exist_ok=True)
    jobs = []
    for x in items:
        if only_ciphered and not x["ciphered"]:
            continue
        for k, im in enumerate(x["images"]):
            jobs.append((os.path.join(out_dir, f"{x['id']}_{k + 1}.jpg"), im["service"] + "/full/full/0/default.jpg"))

    def dl(job):
        path, url = job
        if not os.path.exists(path):
            open(path, "wb").write(_get(url, binary=True))
    with cf.ThreadPoolExecutor(workers) as ex:
        list(ex.map(dl, jobs))
    return len(jobs)


def kyosev_text(out_dir):
    """Plain text of D. Kyosev (ed.), 'Гоце Делчев. Писма и други материали' (1967).
    Used only locally as training text for the language model; not redistributed."""
    os.makedirs(out_dir, exist_ok=True)
    for ch in KYOSEV_CHAPTERS:
        path = os.path.join(out_dir, ch + ".txt")
        if os.path.exists(path):
            continue
        raw = _get(KYOSEV + ch + ".html", binary=True).decode("cp1251", errors="replace")
        raw = re.sub(r"<script.*?</script>|<style.*?</style>", "", raw, flags=re.S)
        raw = re.sub(r"<br\s*/?>|</p>|</tr>|</h\d>", "\n", raw)
        s = html.unescape(re.sub(r"<[^>]+>", "", raw))
        s = re.sub(r"[ \t]+", " ", s)
        open(path, "w").write(re.sub(r"\n\s*\n+", "\n", s))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "data"
    items = catalog(os.path.join(out, "catalog.json"))
    print(len(items), "items;", sum(x["ciphered"] for x in items), "ciphered")
