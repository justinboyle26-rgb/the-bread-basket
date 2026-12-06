"""Apply a saved change from Maya's weekly update page to bakery-data.js.

Used by the scheduled "Bread Basket photo pickup" run. Not part of the website.

  python3 -I tools/apply_weekly_update.py apply CHANGE.json PHOTOS.json
      CHANGE.json: the change document's data from the page's "changes" collection.
      PHOTOS.json: {"<newAsset id>": "/path/to/downloaded.jpg", ...}
  python3 -I tools/apply_weekly_update.py menu MENU_THUMBS.json
      Prints the site/menu document to store on the page (products with thumb ids,
      lists, and "thumbs"), plus "needUpload": photo paths whose file changed and
      need a fresh thumbnail asset. MENU_THUMBS.json is the current site/menu
      "thumbs" map ({} if none), optionally with "new" {path: assetId} entries.
"""
import hashlib, io, json, os, re, sys
from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "bakery-data.js")
PHOTO_RE = re.compile(r"^images/[a-z0-9-]+\.jpg$")


def load():
    s = open(DATA, encoding="utf-8").read()
    i, j = s.index("{"), s.rindex("}")
    head = s[: s.index("window.SITE")]
    return head, json.loads(s[i : j + 1])


def save(head, d):
    out = head + "window.SITE = " + json.dumps(d, indent=2, ensure_ascii=False) + ";\n"
    json.loads(out[out.index("{") : out.rindex("}") + 1])
    open(DATA, "w", encoding="utf-8").write(out)


def slug(n):
    return re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-")


def s(x, n=2000):
    return x.strip()[:n] if isinstance(x, str) else ""


def strs(x):
    return [s(v, 120) for v in x if isinstance(v, str) and s(v, 120)][:40] if isinstance(x, list) else []


def photo(src, name):
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    im.thumbnail((1200, 1200), Image.LANCZOS)
    rel = "images/%s.jpg" % slug(name)
    im.save(os.path.join(ROOT, rel), "JPEG", quality=80, optimize=True)  # no exif passed = stripped
    return rel


def apply(change_path, photos_path):
    ch = json.load(open(change_path))
    photos = json.load(open(photos_path))
    head, d = load()
    prods, problems = [], []
    for p in ch.get("products") or []:
        if not isinstance(p, dict):
            continue
        name = s(p.get("name"), 120)
        if not name:
            continue
        ph = s(p.get("photo"), 200)
        if not (PHOTO_RE.match(ph) and os.path.exists(os.path.join(ROOT, ph))):
            ph = ""
        na = p.get("newAsset")
        if isinstance(na, str) and na:
            if na in photos:
                ph = photo(photos[na], name)
            else:
                problems.append("photo for %s couldn't be read" % name)
        prods.append({"name": name, "desc": s(p.get("desc")), "price": s(p.get("price"), 120),
                      "badge": s(p.get("badge"), 60), "photo": ph, "photoNote": s(p.get("photoNote"), 200)})
    if not prods:
        sys.exit("refusing to save a menu with no breads")
    d["products"] = prods
    d["flavors"] = strs(ch.get("flavors"))
    d["nextWeekFlavors"] = strs(ch.get("nextWeekFlavors"))
    d["nextWeekNote"] = s(ch.get("nextWeekNote"), 500)
    save(head, d)
    print(json.dumps({"ok": True, "problems": problems, "breads": [p["name"] for p in prods]}))


def menu(thumbs_path):
    t = json.load(open(thumbs_path)) if thumbs_path else {}
    new = t.pop("new", {}) or {}
    _, d = load()
    thumbs, need, prods = {}, [], []
    for p in d.get("products", []):
        ph = p.get("photo") or ""
        thumb = ""
        if ph and os.path.exists(os.path.join(ROOT, ph)):
            sha = hashlib.sha256(open(os.path.join(ROOT, ph), "rb").read()).hexdigest()
            if ph in new:
                thumbs[ph] = {"asset": new[ph], "sha": sha}
            elif isinstance(t.get(ph), dict) and t[ph].get("sha") == sha:
                thumbs[ph] = t[ph]
            else:
                need.append(ph)
            thumb = thumbs.get(ph, {}).get("asset", "")
        prods.append(dict(p, thumb=thumb))
    print(json.dumps({"products": prods, "flavors": d.get("flavors", []),
                      "nextWeekFlavors": d.get("nextWeekFlavors", []),
                      "nextWeekNote": d.get("nextWeekNote", ""), "thumbs": thumbs,
                      "needUpload": need}, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1] == "apply":
        apply(sys.argv[2], sys.argv[3])
    else:
        menu(sys.argv[2] if len(sys.argv) > 2 else None)
