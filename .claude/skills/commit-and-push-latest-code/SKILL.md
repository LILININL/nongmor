---
name: commit-and-push-latest-code
description: Use when asked to commit or push the code to GitHub.
category: git-workflow
---

# Commit and push: clear untracked tool noise first, then confirm the remote matches

- Run `git status --short` and `git status -sb` before committing. Untracked tool-state folders are not project code; `.claude/autoharness/` (lock files and session logs) is one. Add such a folder to `.gitignore` in the same commit so `git status` reads clean.
- After committing, confirm with `git log --oneline -1` and `git status -sb`. No `ahead` marker means the push landed.
- Push with `git push` if the terminal reaches GitHub. When it does not, the GitHub Desktop app can fetch and push; after pressing Push, confirm `origin/main` matches the new commit.
- `remote: Repository not found` on push means the GitHub account logged in to the terminal has no access to that repo, not that the repo is gone. Check `gh auth status` (active account) and `git remote -v`, do not retry or change the remote, and hand the push to GitHub Desktop, which holds the account that can push.
- Report only the commit hash and what was pushed. Do not claim the push succeeded until `git status -sb` or a fetch shows it.
