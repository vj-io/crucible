# Rejected at the set step (G16)

`click-argument-show-default` passed every per-task gate and the Harbor
matrix (the files in this folder), then was rejected when the shipped set
was assembled: it changes class `Option` in `src/click/core.py`, which
`click-unique` (planned earlier, slot s02) also changes. docs/TASK_TAXONOMY.md
rule 4 allows no shared top-level symbol, so the later slot was dropped.
The reason is in `rejected/click-argument-show-default/reason.json`; the
rule is in docs/DECISIONS.md.
