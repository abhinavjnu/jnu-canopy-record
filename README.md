# JNU canopy record, 2016–2025

**Evidence page:** https://abhinavkumar.works/jnu-canopy-record/

An open record of places on the Jawaharlal Nehru University campus (New Delhi) where tree canopy, undergrowth or woodland gave way to new construction, building extensions, parking or cleared ground between 2016 and 2025. Each place is shown on seven dated satellite images so anyone can check it.

## What counts

- **Counted:** new construction on the ground, expansion of buildings (extensions, sheds attached to houses), and clearing of trees, shrubs or ground, for example for parking or garden beds.
- **Not counted:** renovation of existing buildings. Hostel roofs were re-tiled with broken-tile mosaic, so roof colour changes on hostels are left out. Each place is tested against 2026 building footprints to separate roof changes from ground changes.

## Results

- **13 confirmed places, 34 plausible.**
  - Confirmed means the change is absent on both Oct 2016 and Sep 2017 imagery and present on at least two later dates.
  - Of the 13: 8 are on the ground, 3 are building expansions, and 2 are new buildings.
- **10 of the 13 confirmed changes happened after November 2019.**
- In faculty/staff housing clusters, about 3.8 times as much canopy turned into open ground as in the rest of the campus (2017 → 2025, canopy-height model).

The full list, with coordinates, change windows and notes, is in `out/verify/verified_places.csv` and on the evidence page.

## Method

1. **Candidate places**
   - A Sentinel-2 NDVI change map (10 m, 2016–2025; `scripts/s2_ndvi.py`, `change.py`).
   - A canopy-height model (Meta/WRI HighResCanopyHeight) run on Esri Wayback imagery from 2016–2025, with the images co-registered (`wayback_mosaic.py`, `colab_chm.py`, `trees.py`, `clearing.py`).
   - Aligned before/after chips read by Google Gemini (`grid_chip.py`, `gemini_label*.sh`, `gemini_collect.py`). The model output is treated as leads only.
2. **Verification by eye**
   - Every candidate was checked on aligned crops (`verify_prep.py` → `out/verify/verdicts.csv`).
   - Survivors were then checked on seven capture dates (`evidence_build.py` → `out/verify/timeline_verdicts.csv`).
   - Places duplicated, outside the campus, explained by viewing angle, season, or the dark 2017 image were rejected.
3. **Field rules:** roof vs ground and renovation vs new construction (`apply_roof.py`, `out/verify/roof_vs_ground.csv`).
4. **Page:** `finalize_data.py`, `embed_data.py` → `site/`. Changes to `site/` deploy to GitHub Pages through `.github/workflows/pages.yml`.

### Imagery dates (Esri Wayback capture dates)

| Captured | Sensor | Resolution |
|---|---|---|
| 2016-10-21 | DigitalGlobe | 0.46 m |
| 2017-09-28 | DigitalGlobe | 0.31 m |
| 2019-11-29 | Maxar | 0.5 m |
| 2022-02-15 | Maxar | 0.5 m |
| 2023-04-06 | Maxar | 0.31 m |
| 2025-02-07 | Maxar | 0.5 m |
| 2025-10-23 | Vantor | 0.5 m (off-nadir) |

## Limits

- At 0.3–0.5 m, satellites do not show lopped branches, undergrowth cleared under a canopy, or roadside tiles. Ground photos are needed for those.
- The Sep-2017 image is dark and the Oct-2025 image is taken at an angle. Both can create or hide apparent change, which is why a place needs several dates to be confirmed.
- The campus boundary comes from OpenStreetMap and may leave out some areas.

## Run it

Python 3.12 with geopandas, rasterio, pystac-client, planetary-computer, odc-stac, rioxarray, scipy, scikit-image and pillow. `colab_chm.py` needs a GPU. Paths are relative to the repo root.

Large rasters and imagery tiles are not committed; the scripts download and rebuild them. To view the page locally:

```bash
python3 scripts/serve_site.py 127.0.0.1 8765
```

## Data sources and licences

- **Satellite imagery:** Esri World Imagery Wayback. Source: Esri, Maxar, Vantor, Earthstar Geographics, and the GIS User Community. The crops in `site/` are shown with this attribution for non-commercial, public-interest research.
- **Sentinel-2:** via Microsoft Planetary Computer (Copernicus).
- **Map data:** © OpenStreetMap contributors (ODbL).
- **Building footprints:** Microsoft Global ML Building Footprints (ODbL).
- **Canopy-height model:** Meta/WRI HighResCanopyHeight (Tolan et al. 2024), used for inference only.
- **Licences for this repo:** code under the MIT licence (see `LICENSE`); verdict tables and notes under CC BY 4.0.

## Contributing

Corrections, ground photos and missed places are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).
