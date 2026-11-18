# R8-C offline archive

R8-C is archived at commit `d495398392d7189924ad128ebbc2ce16bc5c81e6`, including its original R6 catalog and R8-A inputs. Its 1,566-row catalog showed five matched official IDs; official boundaries and complete parcel sets remained blocked. These are observed evidence coverage, not national accuracy, legal validation, or production readiness. Original private captures and checkpoints are not committed; full geometry replay requires them. See the [archived report](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/README.md).

For offline replay from an existing local repository, export the entire pinned tree to an empty directory (not the active checkout), keeping R6 and R8-A at the same version:

```powershell
New-Item -ItemType Directory -Path E:\workspace\r8-c-replay -ErrorAction Stop
 git -c core.autocrlf=false archive d495398392d7189924ad128ebbc2ce16bc5c81e6 | tar -x -C E:\workspace\r8-c-replay
Set-Location E:\workspace\r8-c-replay
New-Item -ItemType Directory -Force .test-tmp | Out-Null
python -m unittest discover -s experiments/r8-c-coverage/tests -v
python -m unittest discover -s experiments/r8-api-transfer/tests -v
python -m unittest discover -s experiments/r6-nationwide-catalog -p test_r6.py -v
python experiments/r8-c-coverage/formats.py build
python experiments/r8-c-coverage/measure.py report
```

Dependencies must already be installed locally; see the archived README. On Windows generated text may use CRLF: normalize line endings for comparisons, while original archived Git blobs remain byte-exact. The active R8-A test reads three archived blobs from local Git objects and fails if the commit or blobs are unavailable. Historical paths in evidence JSON refer to the pinned tree.
