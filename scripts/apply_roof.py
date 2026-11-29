"""Apply the field-knowledge review to site/data.json (input: out/verify/data_before_roof.json).
Field rules from campus residents:
 - Hostel roofs were re-tiled with broken-tile mosaic: colour or tarp changes on HOSTEL roofs are renovation.
 - Renovation of existing buildings is acceptable anywhere and is not counted.
 - What counts: NEW construction on the ground, and EXPANSION of buildings (extensions, sheds attached to houses),
   plus clearing of trees, shrubs and ground (parking, beds) around wardens' ground-floor flats and houses.
'roof_vs_ground.csv' says whether a place sits inside a 2026 building footprint."""
import json
R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
d = json.load(open(f"{R}/out/verify/data_before_roof.json", encoding="utf-8"))
DROP = {"M04": "tarp on a hostel roof (renovation)", "V033": "Tapti wing-end roof (re-tiled hostel roof)",
        "V125": "roof at the end of a hostel wing near Godavari (re-tiled hostel roof)",
        "V032": "tarp on top of an existing staff-quarters building, not new construction on the ground"}
TO_PLAUSIBLE = {
    "M05": "Half of this spot is on the Tapti wing footprint, and hostel roofs were re-tiled, so part of the change may be the roof; the ground next to the corner is bare in 2023–2025 where 2016–2019 show canopy.",
    "V077": "The tarp covers part of the block's footprint: it may be a roof cover (not counted) or an extension at the corner (counted).",
}
SET = {  # id -> (verdict, title, note)
    "V039": ("confirmed", "Poorvanchal house: shed extension built out over tree cover",
             "A shed extension attached to the house appears by Feb 2022 where trees stood up to Nov 2019; the 2026 building footprint now includes it, so this is an expansion of the house, not a roof change."),
    "V050": ("confirmed", "Poorvanchal house: tarp shed extension added",
             "Tarp sheds attached to the house's NE corner appear by Nov 2019 where 2017 shows trees and a small yard; partly inside the 2026 footprint, i.e. an extension of the house."),
    "V026": ("plausible", "Staff-quarters row near Yamuna: continuous structure along the row",
             "By Nov 2019 a continuous light-coloured strip runs along the row over gaps that held canopy in 2016–2017. It could be an extension joining the houses or new roofing; not confirmed."),
    "V083": ("plausible", "Paschimabad house: small tarp shed", "A small blue tarp at the edge of a yard; may be attached to the house."),
    "V120": ("plausible", "Uttarakhand houses: shed over a lane gap", "A grey-roofed shed over the gap between houses."),
    "V121": ("plausible", "Uttarakhand houses: shed or slab at the tree-line edge", "A light-coloured shed or slab at the edge of the trees."),
}
RETITLE = {"V049": "Poorvanchal bungalow: canopy over the house removed or lopped",
           "V103": "Poorvanchal bungalow: shed built beside the house over former tree cover",
           "V036": "Tapti Hostel: ground on the west side cleared (warden-flat corner)",
           "V016": "Koyna Hostel: hedges and green apron cleared at the SW entrance"}
GROUND = {"V008", "M01", "V016", "V036", "V070", "V085", "M03", "V049"}
EXPANSION = {"V039", "V050", "V103"}
NEWBUILD = {"M02", "V057"}
out = []
for it in d["items"]:
    i = it["id"]
    if i in DROP:
        continue
    if i in TO_PLAUSIBLE:
        it["verdict"] = "plausible"; it["timeline_note"] = TO_PLAUSIBLE[i] + " " + (it.get("timeline_note") or "")
    if i in SET:
        v, t, n = SET[i]; it["verdict"] = v; it["title"] = t; it["timeline_note"] = n + (" " + it["timeline_note"] if it.get("timeline_note") and i not in ("V026",) else "")
    if i in RETITLE:
        it["title"] = RETITLE[i]
    it["level"] = ("new building" if i in NEWBUILD else "expansion" if i in EXPANSION else "ground" if i in GROUND else "")
    out.append(it)
d["items"] = out
json.dump(d, open(f"{R}/site/data.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
conf = [i for i in out if i["verdict"] == "confirmed"]
print("confirmed", len(conf), "plausible", sum(i["verdict"] == "plausible" for i in out))
for i in conf:
    print(i["id"], i.get("window"), "|", i["level"], "|", i["title"])
