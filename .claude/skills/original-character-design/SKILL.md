---
name: original-character-design
description: Use when designing an original cartoon character or mascot, or when animating an approved character (ตัวการ์ตูน, มาสคอต, โมจิ, ขยับ) and the user says it does not match the reference (ไม่เหมือน, ไม่เห็น, เหมือนเรฟ).
category: animation
---

# Design original characters as approved stills before making any video

- Never draw, trace, or closely copy an existing character (Molang, Pusheen, Hello Kitty, Sanrio, and similar). Keep the same genre and mood, but invent a new silhouette and name the known character it differs from.
- Make 4 distinct options first. Each option is one character sheet: front, side, and back views, plus 4 expressions (laugh, cry, surprise, sleepy). Generate them in parallel with Codex, then stitch them into one compare image and send it to the user.
- Describe each option in one line (name, look, personality). Ask which one to pick, and do not start animation or video until the user approves a design.
- Favor designs that are easy to animate: simple shapes, flat colors, a thin outline, no long ears or fine detail, and a silhouette that reads at small size.
- Sheet prompt wording is in [references/character-sheet-prompt.md](references/character-sheet-prompt.md).
- After the user approves a design, animate the approved art itself. Have Codex draw each expression on a plain white background at the same pose and size, then cut them out and move them in code (see the character-sprite-animation skill). Never redraw the approved character with canvas shapes: the user rejected a code-drawn version as "ไม่เหมือนเรฟตอนแรก" (not like the first approved reference) and asked to match the reference again.
