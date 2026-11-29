"""Cross-match two independent Gemini passes and make verification sheets for the claims they agree on.
pass1 = out/gemini/*.txt (place-labelled prompt), pass2 = out/gemini2/*.txt (correct dates, no labels).
A pass-1 claim is 'agreed' if pass 2 has a claim of the same family within max(8 m, size/2) on the same chip.
Families: LOSS = tree_removed, shrubs_cleared, new_bare_ground, new_paved_or_tiles, parking, new_structure;
          PRUNE = crown_pruned (matched with LOSS or PRUNE).
Writes out/verify/claims.csv (all claims, both passes, with agreement flags) and
out/verify/sheet_XX.png: 8 agreed claims per sheet, each = 2017-09 | 2025-10 crop (40 m box, red circle).
"""
import glob, json, math, os, re, io, threading, urllib.request, concurrent.futures as cf
import numpy as np, pandas as pd
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from skimage.registration import phase_cross_correlation

R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
plan = pd.read_csv(f"{R}/out/trees/chip_plan.csv").set_index("chip")
LOSS = {"tree_removed", "shrubs_cleared", "new_bare_ground", "new_paved_or_tiles", "parking", "new_structure"}


def parse(d, tag):
    rows = []
    for f in glob.glob(f"{R}/{d}/*.txt"):
        chip = os.path.basename(f)[:-4]
        if chip not in plan.index:
            continue
        m = re.findall(r"```json\s*(.*?)```", open(f).read(), re.S)
        if not m:
            continue
        try:
            items = json.loads(m[-1])
        except Exception:
            continue
        c = plan.loc[chip]
        for it in items:
            try:
                x, y = float(it["x"]), float(it["y"])
            except Exception:
                continue
            rows.append(dict(pass_=tag, chip=chip, kind=c.kind, place=c.label, change=it.get("type"),
                             confidence=it.get("confidence"), size_m=float(it.get("size_m") or 5), x_m=x, y_m=y,
                             note=it.get("note", ""), lat=c.lat + y / 111320.0,
                             lon=c.lon + x / (111320.0 * math.cos(math.radians(c.lat)))))
    return pd.DataFrame(rows)


p1, p2 = parse("out/gemini", 1), parse("out/gemini2", 2)
fam = lambda t: "LOSS" if t in LOSS else ("PRUNE" if t == "crown_pruned" else t)
for df in (p1, p2):
    df["family"] = df.change.map(fam)


def agree(a, b):
    out = []
    for _, r in a.iterrows():
        if r.family not in ("LOSS", "PRUNE"):
            out.append(False); continue
        cand = b[(b.chip == r.chip) & (b.family.isin(["LOSS", "PRUNE"]))]
        d = np.hypot(cand.x_m - r.x_m, cand.y_m - r.y_m)
        out.append(bool((d <= max(8, r.size_m / 2)).any()))
    return out


p1["agreed"] = agree(p1, p2); p2["agreed"] = agree(p2, p1)
allc = pd.concat([p1, p2], ignore_index=True)
os.makedirs(f"{R}/out/verify", exist_ok=True)
# candidates to verify: agreed pass-1 loss/prune claims (medium/high), deduplicated within 6 m on a chip
# chips the second pass never finished (quota): take their pass-1 loss/prune claims as single-pass candidates
no_p2 = ~p1.chip.isin(set(p2.chip))
p1["single_pass"] = no_p2
cand = p1[(p1.agreed | (no_p2 & p1.family.isin(["LOSS", "PRUNE"]))) & p1.confidence.isin(["high", "medium"])].copy()
cand = cand.sort_values(["chip", "confidence"]).reset_index(drop=True)
keep = []
for chip, g in cand.groupby("chip"):
    taken = []
    for i, r in g.iterrows():
        if all(math.hypot(r.x_m - t[0], r.y_m - t[1]) > 6 for t in taken):
            taken.append((r.x_m, r.y_m)); keep.append(i)
cand = cand.loc[keep].reset_index(drop=True)
cand["vid"] = [f"V{i + 1:03d}" for i in range(len(cand))]
allc.to_csv(f"{R}/out/verify/claims.csv", index=False)
cand.to_csv(f"{R}/out/verify/to_verify.csv", index=False)
print(f"pass1 {len(p1)} claims, pass2 {len(p2)}; pass1 loss/prune agreed {int(p1.agreed.sum())}; "
      f"to verify (med/high, dedup) {len(cand)}")
print(cand.groupby('kind').size().to_string())

# ---- crops from Wayback z19, aligned locally
wb = json.load(open(f"{R}/data/wayback.json")); Z = 19
REL = {"2017-09-28": "3201", "2025-10-23": "22869"}


def px(lo, la):
    n = 256 * 2 ** Z
    return (lo + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n


def tile(rid, x, y):
    cache = f"{R}/data/wayback/tiles/{rid}/{Z}"; os.makedirs(cache, exist_ok=True); p = f"{cache}/{x}_{y}.jpg"
    if not os.path.exists(p):
        b = urllib.request.urlopen(wb[rid]["itemURL"].format(level=Z, row=y, col=x), timeout=40).read(); tmp = f"{p}.{os.getpid()}.{threading.get_ident()}"; open(tmp, "wb").write(b); os.replace(tmp, p)
    return Image.open(p).convert("RGB")


def crop(rid, lat, lon, half_m):
    mpp = 156543.03392 * math.cos(math.radians(lat)) / 2 ** Z; hp = half_m / mpp
    cx, cy = px(lon, lat); x0, y0, x1, y1 = cx - hp, cy - hp, cx + hp, cy + hp
    tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0 // 256), int(x1 // 256), int(y1 // 256)
    img = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            img.paste(tile(rid, tx, ty), ((tx - tx0) * 256, (ty - ty0) * 256))
    return img.crop((int(x0 - tx0 * 256), int(y0 - ty0 * 256), int(x1 - tx0 * 256), int(y1 - ty0 * 256))), mpp


def pair(r):
    half = max(20, r.size_m * 1.5)
    a, mpp = crop(REL["2017-09-28"], r.lat, r.lon, half + 15)   # bigger, to allow alignment
    b, _ = crop(REL["2025-10-23"], r.lat, r.lon, half + 15)
    A, B = np.asarray(a).astype("float32"), np.asarray(b).astype("float32")
    h, w = min(A.shape[0], B.shape[0]), min(A.shape[1], B.shape[1]); A, B = A[:h, :w], B[:h, :w]
    try:
        s, _, _ = phase_cross_correlation(B.mean(2), A.mean(2), upsample_factor=4, normalization=None)
        if np.hypot(*s) * mpp < 10:
            A = ndi.shift(A, (s[0], s[1], 0), order=1, mode="nearest")
    except Exception:
        pass
    m = int(15 / mpp)
    A, B = A[m:h - m, m:w - m], B[m:h - m, m:w - m]
    out = []
    for arr in (A, B):
        im = Image.fromarray(np.clip(arr, 0, 255).astype("uint8")).resize((300, 300))
        d = ImageDraw.Draw(im); rr = max(10, r.size_m / 2 / (2 * half) * 300)
        d.ellipse([150 - rr, 150 - rr, 150 + rr, 150 + rr], outline=(255, 0, 0), width=2)
        out.append(im)
    return out


rows = list(cand.itertuples())
with cf.ThreadPoolExecutor(8) as ex:
    pairs = list(ex.map(pair, rows))
for k in range(0, len(rows), 8):
    sub = rows[k:k + 8]; sheet = Image.new("RGB", (2 * 610, 4 * 345), "white"); d = ImageDraw.Draw(sheet)
    for j, r in enumerate(sub):
        a, b = pairs[k + j]; X = (j % 2) * 610; Y = (j // 2) * 345
        sheet.paste(a, (X, Y + 40)); sheet.paste(b, (X + 305, Y + 40))
        d.text((X + 3, Y + 2), f"{r.vid} [{r.kind}] {r.change} ({r.confidence})  {r.lat:.5f},{r.lon:.5f}", fill="black")
        d.text((X + 3, Y + 16), f"{r.note[:95]}", fill=(80, 80, 80))
        d.text((X + 3, Y + 28), "left 2017-09-28 | right 2025-10-23", fill=(0, 0, 160))
    sheet.save(f"{R}/out/verify/sheet_{k // 8:02d}.png")
print("sheets", math.ceil(len(rows) / 8))
