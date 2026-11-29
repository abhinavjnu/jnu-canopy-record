"""Runs ON COLAB (GPU). Meta/WRI HighResCanopyHeight (SSLhuge_satellite) over Wayback mosaics.
Expects in /content/jnu: models/*.py (from facebookresearch/HighResCanopyHeight), mosaics/*.tif
Writes /content/jnu/chm/{label}_{raw|matched}.tif  (float32 metres, same grid as mosaic)
'matched' = each band linearly mapped so its 2nd/98th percentiles equal those of the reference
date (2026-03), to reduce brightness/colour differences between dates.
"""
import os, sys, glob, time, subprocess
import numpy as np, torch, torch.nn as nn
import torchvision.transforms as T

os.chdir("/content/jnu"); sys.path.insert(0, "/content/jnu")
import rasterio
from models.backbone import SSLVisionTransformer
from models.dpt_head import DPTHead

CK = "SSLhuge_satellite.pth"
if not os.path.exists(CK):
    subprocess.run(["wget", "-q", "-O", CK, "https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/models/"
                    "saved_checkpoints/SSLhuge_satellite.pth"], check=True)


class SSLAE(nn.Module):
    def __init__(self):
        super().__init__()
        self.backbone = SSLVisionTransformer(embed_dim=1280, num_heads=20, out_indices=(9, 16, 22, 29), depth=32)
        self.decode_head = DPTHead(classify=True, in_channels=(1280,) * 4, embed_dims=1280,
                                   post_process_channels=[160, 320, 640, 1280])

    def forward(self, x):
        return self.decode_head(self.backbone(x))


dev = "cuda"
m = SSLAE().eval()
import numpy.core.multiarray as _ma
_safe = [(_ma.scalar, "numpy.core.multiarray.scalar"), np.dtype] + \
        [type(np.dtype(t)) for t in ("float64", "float32", "int64", "int32", "bool")]
with torch.serialization.safe_globals(_safe):  # keep weights_only=True; allow only numpy scalar types
    sd = torch.load(CK, map_location="cpu", weights_only=True)["state_dict"]
sd = {k.replace("chm_module_.", ""): v for k, v in sd.items()}
print("load:", m.load_state_dict(sd, strict=False), flush=True)
m = m.to(dev)
torch.backends.cuda.matmul.allow_tf32 = True; torch.backends.cudnn.allow_tf32 = True
norm = T.Normalize((0.420, 0.411, 0.296), (0.213, 0.156, 0.143))

files = sorted(glob.glob("mosaics/*.tif"))
ref = [f for f in files if "2026-03" in f][0]
with rasterio.open(ref) as r:
    refimg = r.read()
refq = [np.percentile(refimg[b][refimg[b] > 0], [2, 98]) for b in range(3)]
os.makedirs("chm", exist_ok=True)
S, ST, C0 = 256, 128, 64  # tile, stride, keep centre [64:192]


def predict(img):  # img: float32 (3,H,W) in 0..1
    _, H, W = img.shape
    out = np.zeros((H, W), "float32"); cnt = np.zeros((H, W), "float32")
    ys = list(range(0, H - S + 1, ST)); xs = list(range(0, W - S + 1, ST))
    if ys[-1] != H - S: ys.append(H - S)
    if xs[-1] != W - S: xs.append(W - S)
    coords = [(y, x) for y in ys for x in xs]
    t = torch.from_numpy(img)
    for i in range(0, len(coords), 32):
        cb = coords[i:i + 32]
        batch = torch.stack([t[:, y:y + S, x:x + S] for y, x in cb]).to(dev)
        with torch.no_grad():
            p = (10 * m(norm(batch))).float().relu().squeeze(1).cpu().numpy()  # fp32/TF32: fp16 overflowed
        for (y, x), pi in zip(cb, p):
            y0 = 0 if y == 0 else C0; x0 = 0 if x == 0 else C0
            y1 = S if y == H - S else S - C0; x1 = S if x == W - S else S - C0
            out[y + y0:y + y1, x + x0:x + x1] += pi[y0:y1, x0:x1]
            cnt[y + y0:y + y1, x + x0:x + x1] += 1
    return out / np.maximum(cnt, 1)


for f in files:
    lab = os.path.basename(f).split("_")[0]
    with rasterio.open(f) as r:
        a = r.read().astype("float32"); prof = r.profile
    prof.update(count=1, dtype="float32", compress="deflate", photometric=None, predictor=2)
    prof.pop("photometric", None)
    for mode in ("raw", "matched"):
        if mode == "matched" and "2026-03" in f:
            continue
        x = a.copy()
        if mode == "matched":
            for b in range(3):
                lo, hi = np.percentile(x[b][x[b] > 0], [2, 98]); rlo, rhi = refq[b]
                x[b] = (x[b] - lo) * (rhi - rlo) / (hi - lo) + rlo
        x = np.clip(x / 255.0, 0, 1)
        t0 = time.time(); chm = predict(x)
        with rasterio.open(f"chm/{lab}_{mode}.tif", "w", **prof) as d:
            d.write(chm, 1)
        print(lab, mode, f"{time.time() - t0:.0f}s  mean {chm.mean():.2f} m  >3m {np.mean(chm > 3) * 100:.1f}%",
              flush=True)
print("DONE")
