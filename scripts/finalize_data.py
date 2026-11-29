"""Apply the 7-date timeline review to site/data.json: override verdicts, add change windows, drop rejected."""
import json, pandas as pd
R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
d = json.load(open(f"{R}/site/data.json"))
tv = pd.read_csv(f"{R}/out/verify/timeline_verdicts.csv").set_index("id")
v = pd.read_csv(f"{R}/out/verify/verdicts.csv").set_index("vid")
out = []
for it in d["items"]:
    if it["id"] in tv.index:
        r = tv.loc[it["id"]]
        it["verdict"] = r.verdict
        it["window"] = r.window if isinstance(r.window, str) else ""
        it["timeline_note"] = r.timeline_note
        if it["id"] == "V057":
            it["title"] = "New residential block in woodland west of the Kaveri water tank"
    else:
        it.setdefault("window", ""); it.setdefault("timeline_note", "")
    if it["verdict"] in ("confirmed", "plausible"):
        out.append(it)
d["items"] = out
json.dump(d, open(f"{R}/site/data.json", "w"), ensure_ascii=False, indent=1)
c = pd.Series([i["verdict"] for i in out]).value_counts()
print(c.to_string())
print(pd.Series([i["window"] for i in out if i["verdict"] == "confirmed"]).value_counts().to_string())
