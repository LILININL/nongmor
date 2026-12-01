# Contact-sheet check for doctor-kid layouts

## Steps
1. Copy the plugin into the session scratchpad, leaving out `out/`: `rsync -a --exclude out/ doctor-kid/ <scratchpad>/dk/`.
2. Build one test scene per template with a scratch-only generator (for example `<scratchpad>/dk/mk.js`). Use a short, a long and a two-line label for each template.
3. Render the stills at each scene's end time: `node engine/render.js stills <end-time>`. In zsh, split a word list with `${=TS}`.
4. Crop the drawing band: `ffmpeg -i frame.png -vf "crop=iw:900:0:380" crop.png`.
5. Tile the crops into one sheet: `ffmpeg -pattern_type glob -i 'crop*.png' -vf tile=4x3 sheet.png`.
6. Open the sheet with Read and judge by eye. Check each label against the icon, lines and borders around it.

## Defect classes seen
- Labels drawn on top of icons or branch lines (thought bubble, mindmap).
- Center or top labels too small to read (venn, pyramid).
- Floating labels far from their object (balance pan).
- Small overlaps between labels and shapes (spiral, bars, equation).
- Missing heading in proscons: the dispatcher calls `T[id](B, L, img)`, so a template's third parameter receives the image instead of its default. Guard non-string third arguments before using defaults.

## Safety
Never edit the real `scene.js` or `clip/` while testing. Do all test renders from the scratch copy.