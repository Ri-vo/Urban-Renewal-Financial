# C1 research archive and offline replay

The active C1 verification is `python -m tools.verify c1`; DEV1 replay uses
`python -m tools.replay_dev1` and `domain/quantity/c1_engine.py`. The original
C1 research tree is available in Git at commit
`0442c66851233c1e8ffe16c9a95d77825525616d`, path
`experiments/c1-quantity-validation/`. R9 uses commit
`9ee53654d43d1c04e8edf98b5080d810b0023ca0` for its historical lock.
Full Git history must be available for the pinned blob checks.

To restore and run the original research validation in a new empty directory:

```powershell
New-Item -ItemType Directory -Path E:\workspace\c1-historical -ErrorAction Stop
git archive --format=tar --output E:\workspace\c1-historical\c1.tar 0442c66851233c1e8ffe16c9a95d77825525616d -- experiments/c1-quantity-validation
tar -xf E:\workspace\c1-historical\c1.tar -C E:\workspace\c1-historical
Set-Location E:\workspace\c1-historical\experiments\c1-quantity-validation
python run_validation.py
```

This replay produces 46 contract tests and 24 independent integer-grid cases.
It does not establish legal correctness, actual project finance or feasibility.

The exact pre-removal Windows working-tree snapshot, including local ignored
files and original line endings, is in
`E:\workspace\urf-local-archive\c1-snapshot-cmkzft7e\c1-current-snapshot.zip`;
its accompanying `manifest.json` records each raw SHA-256, Git comparisons,
and locally missing tracked files (none). Restore it to a **new empty**
directory with:

```powershell
Expand-Archive -LiteralPath E:\workspace\urf-local-archive\c1-snapshot-cmkzft7e\c1-current-snapshot.zip -DestinationPath E:\workspace\c1-snapshot-restore
Set-Location E:\workspace\c1-snapshot-restore\experiments\c1-quantity-validation
python run_validation.py
```

Running the historical validator writes its reports in the restored copy.
The snapshot contains local ignored cache files; treat it as a local archive,
not a source for committing generated files.
