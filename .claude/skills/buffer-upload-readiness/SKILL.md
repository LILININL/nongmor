---
name: buffer-upload-readiness
description: Use when posting a clip to Buffer or อัพขึ้น buffer.
category: content-production
---

# Check Buffer posting setup before promising an upload

- Before saying a clip or episode will go to Buffer, run `ls buffer-settings.json` and `which rclone` in the project root. Posting needs both: the key file (gitignored, per machine) and rclone for the Google Drive link step.
- If either is missing, say so in Thai and ask which machine holds the setup. Do not guess a key, do not print the key, and do not start a download-then-post chain that will fail at the Buffer step.
- Downloading finished episodes can proceed on its own. Only the posting step waits for the setup.
- Verify the file with ffprobe before any post. Facebook reels reject clips over 90 seconds.
- Installing rclone alone does not unblock posting. `upload_clip` needs a remote named `gdrive`. Do not create it with the bare `rclone config create gdrive drive scope=drive`, because that uses rclone's shared OAuth client, which Google throttles so uploads stall (the code in `nongmor.py` `upload_clip` warns about this). The remote must be built on the user's own Desktop OAuth client, so ask the user for that client rather than inventing one. Then the user completes the browser sign-in themselves.
- Keep the Drive sign-in on the user's side: state the auth URL only if they need it, and do not claim the upload succeeded until Buffer confirms it.
- Clip files in `final/` are picked up only when the filename ends in `(nongmor-<key>)` or `(long-<key>)` and a matching `.mp4` sits beside a `.txt`. The `.txt` opens with the title line, then the description paragraph, then a `#` tag line. Check this with `pending_clips()` before saying clips are ready.
- Series episodes are staged the same way (`nongmor-moluang-epNN`). Confirm the Buffer key and the rclone remote first, then post in the order the user chose.

Evidence of the gap on 2026-11-10: the Mac project had no `buffer-settings.json`, `buffer-posts.json` or `youtube-settings.json`, and `rclone` was not installed.
