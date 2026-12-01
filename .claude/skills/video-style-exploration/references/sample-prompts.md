# Sample prompts for style candidates

Use one shared scene text so the samples compare only the look. Example scene from the 2026-11-23 session: early morning, a tired but smiling Thai mother in an apron hands a tied plastic lunch bag to her teenage son in a white school uniform, warm sunrise light, heartfelt mood, landscape 16:9, no text anywhere.

Candidate looks tried in that session (each a style prefix in front of the shared scene):
- Cute 3D claymation / plasticine figures, big heads, visible clay texture, miniature set.
- Soft watercolor and colored-pencil picture book, cute round-faced characters, warm paper texture.
- Handmade felt and wool plush dolls, button eyes, cozy craft diorama.
- Clean flat vector, cute rounded characters, pastel palette, Korean webtoon feel.

Draw them with `longstory.codex_batches(folder, jobs, [], intro, print, workers=4, timeout=900)`, with one job per look and no `-m` flag, saving to `previews/<style>-<YYYYMMDD>/`.
