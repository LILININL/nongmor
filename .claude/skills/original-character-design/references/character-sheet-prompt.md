# Character sheet prompt (Codex, one image per option)

Use one landscape 16:9 sheet on a plain soft pastel background.

- Layout: a large front view on the left; on the right, a small side view, a back view, and a row of 4 expression heads (happy laughing, crying with big tears, surprised, sleepy).
- Style: simple shapes that are easy to animate, flat soft colors, thin warm-brown hand-drawn outline, gentle soft shading.
- Constraints: must NOT look like Molang (no white bunny, no long rabbit ears), and NOT like Hello Kitty, Pusheen, Sanrio, or any existing character. No text, letters, or labels anywhere.
- Duo options: show both characters together on the same sheet.
- Run 4 options in parallel (e.g. `longstory.codex_batches`, workers=4, timeout 900), then stitch with ffmpeg `xstack` into one compare image.
