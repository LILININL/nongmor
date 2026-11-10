---
name: buffer-upload-readiness
description: Use when posting a clip to Buffer, อัพขึ้น buffer, อัพต่อ, ลง TikTok/Facebook, or uploading pending episodes.
category: content-production
---

# Check Buffer posting setup before promising an upload

- Before saying a clip or episode will go to Buffer, run `ls buffer-settings.json` and `which rclone` in the project root. Posting needs both: the key file (gitignored, per machine) and rclone for the Google Drive link step.
- If either is missing, say so in Thai and ask which machine holds the setup. Do not guess a key, do not print the key, and do not start a download-then-post chain that will fail at the Buffer step.
- Downloading finished episodes can proceed on its own. Only the posting step waits for the setup.
- When the user asks the assistant to finish pending uploads, the assistant uploads and posts them itself through the program. Do not split the files out for the user to drag into Buffer by hand; that duplicates posts once the program later sees them.
- Verify the file with ffprobe before any post. Facebook reels reject clips over 90 seconds.
- If TikTok rate-limits or rejects a clip, schedule every episode that did not go through to TikTok for the next day. Facebook keeps posting right away.
- Installing rclone alone does not unblock posting. `upload_clip` needs a remote named `gdrive`. Do not create it with the bare `rclone config create gdrive drive scope=drive`, because that uses rclone's shared OAuth client, which Google throttles so uploads stall (the code in `nongmor.py` `upload_clip` warns about this). The remote must be built on the user's own Desktop OAuth client, so ask the user for that client rather than inventing one. Then the user completes the browser sign-in themselves.
- When the user says an upload path was already built ("อัพตรงผ่าน api google drive ... เคยทำไว้อยู่"), find that setup before proposing a new one: `drive_api_diagnostic.py` and the user's Windows `%APPDATA%\rclone\rclone.conf` hold their own OAuth client. Ask the user to copy the file over. Never paste its contents into chat.
- Keep the Drive sign-in on the user's side: state the auth URL only if they need it, and do not claim the upload succeeded until Buffer confirms it.
- Covers: Buffer does not accept a thumbnail URL, so the cover is the opening frame of the MP4 itself. Check the first frame of the clip, not a separate thumbnail upload.
- Only write `posted.txt` (or a clip's job record) after Buffer confirms the post. Never mark clips as posted to clear a queue, even when the user clicks a "บันทึกว่าลงแล้ว"-style button; if a wrong mark was written, remove those lines before the program reads the file.
- Clip files in `final/` are picked up only when the filename ends in `(nongmor-<key>)` or `(long-<key>)` and a matching `.mp4` sits beside a `.txt`. The `.txt` opens with the title line, then the description paragraph, then a `#` tag line. Check this with `pending_clips()` before saying clips are ready.
- Series episodes are staged the same way (`nongmor-moluang-epNN`). Confirm the Buffer key and the rclone remote first, then post in the order the user chose.
- Do not drive Buffer's web upload through the Chrome extension for clips: its file attach refuses anything over 10 MB, and episodes run 30–45 MB. Use the Drive upload path (`upload_clip`) then `publish_pending`.
- Batch Drive uploads run one clip at a time with a retry loop and a pause between clips. The shared rclone Google connection hits a per-minute limit, so a burst of uploads fails most clips; retry each failed clip after about 90 seconds and report how many actually uploaded.
- A throwaway script in the session scratchpad that imports `nongmor` needs `PYTHONPATH=<project root>` set, because the scratchpad folder is on `sys.path` instead of the project. Without it the import fails with `ModuleNotFoundError: No module named 'nongmor'`.

Evidence of the gap on 2026-11-10: the Mac project had no `buffer-settings.json`, `buffer-posts.json` or `youtube-settings.json`, and `rclone` was not installed.
