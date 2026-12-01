---
name: character-turnaround-3d
description: Use when splitting a 4-view character turnaround sheet.
category: character-design
---

# Turnaround sheet first, then split it for 3D

Generate all four orthographic views in one image, then split it with the script. Never crop the views by hand, because one image keeps the scale and ground line consistent across views.

- Prompt: one row, four copies of the same character, same size, same ground line. Order: front, left (head pointing left), back, right (head pointing right). Orthographic flat views with no perspective. Pure plain white background, no shadows, no floor, no text, no labels. Wide landscape.
- Split: `uv run --with pillow python scripts/split_turnaround.py turnaround.png out_dir`. The script writes front.png, left.png, back.png, right.png as 1024x1024 transparent images at one shared scale.
- If the script says it found a count other than 4 figures, look at the sheet and report it. Do not regenerate automatically, because each generation is paid.
- Look at the four outputs before modeling. Confirm the feet share one baseline.
- Before feeding views to image-to-3D, confirm every asymmetric detail (tail side, ear, scarf end, accessory) sits on the same side in every view. A mismatch made the 3D model grow a stray slab and a second tail; regenerate the sheet with that detail named explicitly instead of modeling around it.

The script is in scripts/split_turnaround.py.
