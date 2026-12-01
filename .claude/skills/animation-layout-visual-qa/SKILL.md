---
name: animation-layout-visual-qa
description: Use when drawn layout labels overlap, are tiny, or cut off.
category: visual-qa
---

# Verify drawn layouts from rendered stills

Judge a drawn layout from rendered frames, not from reading the template code. When the user reports one broken case, sweep every template in the dispatch table, not only the reported one.

- Test in a scratch copy of the plugin; never edit the real `scene.js` or `clip/` while testing.
- Render stills, crop the drawing band, tile them into one contact sheet, and view it with Read.
- Give each template a short, a long and a two-line label.
- When several templates fail the same way, fix the shared drawing helper once.

Steps, commands and known defect classes: see `references/contact-sheet-steps.md`.
