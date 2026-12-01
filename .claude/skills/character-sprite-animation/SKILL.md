---
name: character-sprite-animation
description: Use when cutting out or animating character sprites, or when moving an approved cartoon character (ขยับ, อนิเมชั่น, ตัดแปะ, ไม่สมูท) looks like cut-paste.
category: animation
---

# Animate approved character art as cut-out sprites

Cut each Codex expression image into a transparent PNG that shares one anchor, then draw those sprites in the scene. Never redraw the character with canvas shapes.

- Generate one image per expression on plain white, same pose, scale, outfit and tail. Keep them as `sprites-src/<name>.png`.
- Run [scripts/make_sprites.py](scripts/make_sprites.py). It flood-fills white from the corners, writes transparent PNGs to `sprites/`, and records w, h, ax, ay and bw per sprite in `sprites/sprites.json`.
- Anchor every expression at the same bottom-center point so the face swaps without the body jumping. Scale all sprites to one TARGET height, not per image.
- Position overhead marks (?, !, z) from the sprite's measured height times the scale, never from a fixed constant. After changing character size, re-render stills before the full video.
- Check the cutout on a light and a dark background in one contact sheet. A white halo or clipped tail means raise the flood threshold or fix the source image.
- Load sprites in the scene's init step (await the loader) before the first frame draws.

- Sprites moved as whole pieces look like cut-paste. Cut-out motion is fine for cheap stills, but for smoother motion (hops, tail swings, a box that gives way) offer image-to-video from the approved still instead, using the still as start frame and the landing pose as end frame. Price every candidate model with estimate_only first, compare cost per shot, and generate only after the user picks one.

Verify with `node engine/render.js stills <t...>`, tile the PNGs with ffmpeg, then view the sheet with Read.
