#!/usr/bin/env bash
# Label one before/after chip with Gemini (Antigravity `ag`, Gemini 4 Hydrogen).
# Usage: gemini_label.sh CHIP LABEL HALF_M
# Writes out/gemini/CHIP.txt (raw answer, ends with a ```json block).
set -u
cd "$(dirname "$0")/.."
chip="$1"; label="$2"; half="$3"
out="out/gemini/${chip}.txt"
[ -s "$out" ] && grep -q '```json' "$out" && exit 0
prompt="Open the image file out/trees/chips/ai/${chip}.png and inspect it visually. Do NOT create, edit or delete any file; only answer.

Context: JNU campus, New Delhi. Place: ${label}. Left = Esri Wayback satellite imagery release 2018-11 (darker exposure), right = release 2026-03. The two are co-registered (small residual offsets of 1-3 m are possible; tall roofs may lean differently). Axes are metres east (x) and north (y) of the chip centre, range -${half}..${half}, yellow grid every 20 m.

Task: list every visible change in vegetation or land cover between 2018 and 2026, especially near buildings and road edges:
- tree_removed: a crown present in 2018 is gone in 2026
- crown_pruned: a tree is still there but its crown is clearly smaller / branches lopped
- shrubs_cleared: low undergrowth / bushes cleared, ground now bare or paved
- new_paved_or_tiles: new paved surface, footpath, tiles, concrete apron
- new_bare_ground: new bare soil/clearing
- new_structure: new building, extension, shed, tarp structure
- parking: new or enlarged area with parked vehicles
- vegetation_gain: clearly more canopy in 2026
- cannot_tell: area where lighting, shadow, season or blur prevents a judgement
Be conservative: the 2018 image is darker and the dates differ in season (Nov vs Mar), so do not call leaf-thinning or exposure differences a removal. Use 'high' confidence only when the change is unambiguous.

Answer with a short note, then ONE fenced \`\`\`json block containing a list of objects with keys:
x, y (centre in metres, numbers), size_m (approx. diameter or longest side, number), type (one of the types above), confidence (high|medium|low), note (<= 25 words).
Return [] if you see no change."
timeout 600 ag "$prompt" > "$out" 2>&1
