"""Embed site/data.json into site/index.html as <script id="placedata" type="application/json">.
Re-run after finalize_data.py so the page works without fetching data.json (some browsers block it)."""
import json, re
R = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "site")
html = open(f"{R}/index.html", encoding="utf-8").read()
data = json.dumps(json.load(open(f"{R}/data.json", encoding="utf-8")), ensure_ascii=False).replace("</", "<\\/")
block = f'<script id="placedata" type="application/json">{data}</script>'
if 'id="placedata"' in html:
    html = re.sub(r'<script id="placedata" type="application/json">.*?</script>', lambda m: block, html, flags=re.S)
else:
    html = html.replace("<script>\n(function(){", block + "\n<script>\n(function(){", 1)
open(f"{R}/index.html", "w", encoding="utf-8").write(html)
print("embedded", len(data), "bytes;", 'id="placedata"' in html)
