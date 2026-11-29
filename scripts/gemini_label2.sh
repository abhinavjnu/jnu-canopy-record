#!/usr/bin/env bash
# Second, independent Gemini pass on the same chips, with correct capture dates and no place label.
# Usage: gemini_label2.sh CHIP HALF_M   -> out/gemini2/CHIP.txt
set -u
cd "$(dirname "$0")/.."
chip="$1"; half="$2"
out="out/gemini2/${chip}.txt"
[ -s "$out" ] && grep -q '```json' "$out" && exit 0
prompt="Open the image file out/trees/chips/ai/${chip}.png and inspect it visually. Do NOT create, edit or delete any file; only answer.

It shows one place on a university campus in Delhi (dense dry-deciduous woodland with buildings and roads). LEFT = satellite image captured 2017-09-28 (post-monsoon, darker exposure). RIGHT = satellite image captured 2025-10-23 (post-monsoon). Both are co-registered; residual offsets of 1-3 m are possible. IMPORTANT: the 2025 image is taken off-nadir, so tall tree crowns lean sideways and can hide roads, paths and ground next to them; a road or path that is visible in 2017 but covered by crowns in 2025 is NOT a vegetation gain, and a paved road seen in 2025 is NOT cleared woodland unless it was tree-covered ground (not road) in 2017. Axes are metres east (x) and north (y) of the chip centre, range -${half}..${half}; yellow grid every 20 m.

List only changes you can actually see, near buildings, roads and in woodland:
tree_removed (crown present 2017, gone 2025), crown_pruned (crown clearly smaller), shrubs_cleared (low vegetation gone, ground bare/paved), new_paved_or_tiles, new_bare_ground, new_structure (building, extension, shed, tarp), parking (new/enlarged area with vehicles), vegetation_gain, cannot_tell.
Use 'high' confidence only when unambiguous. Do not guess.

Answer with a short note, then ONE fenced \`\`\`json block: a list of objects with keys x, y (metres), size_m, type, confidence (high|medium|low), note (<= 25 words). Return [] if nothing changed."
timeout 600 ag "$prompt" > "$out" 2>&1
