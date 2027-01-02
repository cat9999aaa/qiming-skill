# Preserve hand-edited rules after WRITE_CONFLICT

## Save the diff first

A teammate edits `AGENTS.md` and the next initialization reports `WRITE_CONFLICT`. Preserve the current diff and untracked files before diagnosing the conflict. Restoring the whole file could erase useful work.

## Locate the managed region

Check that each marker occurs once, in order. Look for manual edits inside the generated block. If a path is a symlink, confirm its real target and the allowed scope. Keep the link intact while investigating.

## Preview again

Move lasting handwritten instructions outside the managed block. Restore a generated region only from a known previous version. Run `qiming init --root . --dry-run` to inspect the plan again, then verify the eventual change file by file.
