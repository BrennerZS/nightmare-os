# Independence from other projects

NIGHTMARE OS is a new project. It does not use any previous distribution of the author as a base: no files were copied, no code imported, no build scripts reused, no earlier configuration relied on, and no earlier component is assumed to exist.

What is used, because it is public and licensed for this: Arch Linux, Archiso, the BlackArch repositories and tools, and other licensed open-source software. Each dependency is listed in `packages/` and `docs/LICENSING.md`.

How this is enforced: `scripts/check-independence.sh` fails when any file outside the documents that discuss independence refers to the earlier project. It runs in CI (`make independence`) and in the test suite.

Verification done on 2026-12-19: the working machine contained no files from an earlier project, and the repository history starts from an empty directory.
