# Contributing

This record improves with local knowledge. Useful contributions:

## 1. Ground truth for a place on the map
Open an issue titled with the place number and name from the [evidence page](https://abhinavkumar.works/jnu-canopy-record/). Include:
- what happened, if you know (felling, lopping, parking, shed, beds, storm damage, renovation), and roughly when;
- photos with the date taken, and the location (GPS in the photo or coordinates);
- whether it is new construction on the ground, an expansion of a building, or renovation of an existing building
  (renovation, including hostel roof re-tiling, is not counted as loss).

## 2. A place we missed
Open an issue with coordinates (lat, lon) and a short description. If you can, compare the
[Esri Wayback](https://livingatlas.arcgis.com/wayback/) releases for that spot and name the dates
before and after the change.

## 3. Corrections
If a "confirmed" or "plausible" place is wrong, say why (for example "this clearing existed in 2015",
"this is a lawn, not woodland", "this is roof work"). Verdicts are kept in `out/verify/verdicts.csv`,
`out/verify/timeline_verdicts.csv` and `scripts/apply_roof.py`; a pull request that edits them with a
one-line reason is ideal.

## 4. Code
The pipeline is in `scripts/` (see README for the order). Please keep paths relative to the repo root,
do not commit API keys or large rasters, and describe how you checked your change.

## Ground rules
- Report places and changes, not people. Do not name residents.
- Keep claims to what the images or your photos show; mark anything uncertain as plausible.
