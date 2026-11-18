# C4 repository retention audit · 2026-11-08

Baseline [`main@9bec4a74`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/9bec4a7447e2daeb932774ee28772ae15cd52396) is the merge of [PR #68](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/68). This is a dated inventory. The [C4 Session Tracker task](https://app.notion.com/p/412605450adc81b9a34dccb572786229) owns the task disposition. [Execution & Collaboration](https://app.notion.com/p/50f605450adc83ae9c4081d7c76d06fc) and [AGENTS.md](../AGENTS.md) govern their respective scopes.

## Remote branch snapshot and action

The initial remote inventory contained **60 branches**. Against the baseline there were **47 non-default ancestor tips** and **12 divergent tips**. Git reachability is the gate for preserving commits. A closed or even merged PR does not establish that its branch's current tip is in main. The sole open PR before C4 was [#64 (B3)](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/64), head `fix/b3-contract-remedies-20261108@47afabd5cb18119b5ece0d014e9ba649975c7198`, base `main`. Its head and base were retained.

Pruned only the eight completed C0–C3 remote refs below. Each frozen remote SHA matched the merged PR head and the exact second parent of the first-parent merge on main. Candidates were absent from the open PR head/base and the existing checkout's registered worktrees. A literal reference search across the captured remote tips found no candidate names in the workflows, Markdown, Python, JSON, TOML, YAML, PowerShell or shell files checked. An atomic push used an expected SHA lease for each deletion. A fresh remote listing immediately afterward contained **52 refs**, with all 52 retained SHAs unchanged. Each removed branch can be recovered from its full tip below and remains reachable via the recorded merge and PR. No local branches or worktrees were removed. Older no-ahead branches remain outside this narrow C0–C3 allowlist.

| Merged PR | Merge commit on main | Preserved tip |
| --- | --- | --- |
| [#60](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/60) | [`c89d6731`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/c89d6731f08e2aa63f384a5c5391143dc262770b) | `e8a40d51dadc6ae070cb5ab1aba190e97233dcb5` |
| [#61](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/61) | [`d825bc65`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/d825bc65a55a67d626759672b5147d7e1db0dae2) | `b36d64b5a3edcde6d3c561adcd9430becfd71454` |
| [#62](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/62) | [`868740fa`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/868740fabf6561e4e580ae0a6a0d6ac136403ed8) | `f9d32851fde5271ac5e29266d6bad6f5aa0ac47d` |
| [#63](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/63) | [`451679a3`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/451679a33ac246691b8818141c7ff19d631d01b5) | `9aeb9b988a0d96fd968f2e9c5b1fc9b3a419f986` |
| [#65](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/65) | [`b0275f56`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/b0275f56dd4d184f58be7fe25e650c5c502ebe27) | `cdf55027b5b3793c91f46fd087687b16a459da64` |
| [#66](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/66) | [`b9adb2b2`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/b9adb2b2689270d5ba8811b4ab0470df0b43989e) | `cff0743f9647e2d54eeb063bd0f9d226c2241107` |
| [#67](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/67) | [`553f3ffb`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/553f3ffb248cab136a34975079d5bf622c2d23b9) | `20f684349447f1c5eacbd4ce3dc8973a6e869144` |
| [#68](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/68) | [`9bec4a74`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/9bec4a7447e2daeb932774ee28772ae15cd52396) | `1dccf956aff7a0aac32590309d8fadc633a37bf7` |

`Behind` counts commits exclusive to baseline main, and `Ahead` counts commits exclusive to the branch (`git rev-list --left-right --count BASE...TIP`). The following rows describe the **pre-prune** snapshot, before creating the C4 branch.

| Remote branch | Tip | Behind | Ahead | Disposition |
| --- | --- | ---: | ---: | --- |
| `chore/c0-architecture-inventory-20261108` | `e8a40d51dadc6ae070cb5ab1aba190e97233dcb5` | 40 | 0 | Pruned after [#60](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/60) |
| `chore/c2-test-command-registry-20261108` | `f9d32851fde5271ac5e29266d6bad6f5aa0ac47d` | 29 | 0 | Pruned after [#62](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/62) |
| `chore/c3-runtime-boundary-regression-20261108` | `9aeb9b988a0d96fd968f2e9c5b1fc9b3a419f986` | 33 | 0 | Pruned after [#63](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/63) |
| `chore/c3a-r2-engine-promotion-20261108` | `cdf55027b5b3793c91f46fd087687b16a459da64` | 14 | 0 | Pruned after [#65](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/65) |
| `chore/c3b-c1-engine-promotion-20261108` | `cff0743f9647e2d54eeb063bd0f9d226c2241107` | 6 | 0 | Pruned after [#66](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/66) |
| `chore/c3c-dev1-finance-package` | `20f684349447f1c5eacbd4ce3dc8973a6e869144` | 3 | 0 | Pruned after [#67](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/67) |
| `chore/c3d-b1-r3-evidence-audit` | `1dccf956aff7a0aac32590309d8fadc633a37bf7` | 4 | 0 | Pruned after [#68](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/68) |
| `chore/ci-agent-workflow` | `3882c414bfc6c85a3b1825548c90ee30542e8c3a` | 193 | 2 | #4 merged from an earlier tip; current tip has two commits outside main |
| `chore/h2-frontend-cleanup` | `582ea6398b8085eefe180b9e906ea9ca3e3bea21` | 42 | 0 | Retain; existing local worktree |
| `chore/notion-github-evidence-boundary` | `49b3ac4b2d6c444e8f5642af98def034c41c1dfc` | 108 | 0 | Retain; outside C0–C3 allowlist |
| `chore/revert-c1-squash-for-merge-graph` | `b6da1cb4dd714a78407512f378a4e771f74b0dd7` | 190 | 0 | Retain; outside C0–C3 allowlist |
| `chore/rt6-legacy-ui-cleanup` | `002ab198a1ed8e773afd262ba29a0b2b66f4843a` | 47 | 0 | Retain; existing local worktree |
| `chore/scope-merge-gates-20261105` | `685a924e6cee28e710c8705a8035ace849400226` | 152 | 0 | Retain; outside C0–C3 allowlist |
| `docs/c1-repository-navigation-20261108` | `b36d64b5a3edcde6d3c561adcd9430becfd71454` | 38 | 0 | Pruned after [#61](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/61) |
| `docs/frontend-api-consumer-contract-20261108` | `0b087a6892bdd7b6f032b43c1fb8fe122098e526` | 71 | 0 | Retain; outside C0–C3 allowlist |
| `docs/rule-ownership-change-lifecycle` | `6a7eb89edfc52ea94e86d66daa37eb43910715b6` | 106 | 0 | Retain; outside C0–C3 allowlist |
| `experiment/c1-quantity-validation` | `d4fceb3b4609c20775823ac80e78e5cfb00835b0` | 184 | 0 | Retain; existing local worktree |
| `experiment/g1-official-boundary` | `289ee80fa169dfd29087a391a3f334c0e5fdef2b` | 143 | 0 | Retain; outside C0–C3 allowlist |
| `experiment/r2-screening-rules` | `c18351f43d76c4f71ed2b0fcb1658b02be0d6a77` | 190 | 0 | Retain; outside C0–C3 allowlist |
| `experiment/r3-alpha-closure-20261105` | `a5cc4342dd945d9ad48c101812723eb90790516f` | 158 | 0 | Retain; existing local worktree |
| `experiment/r3-evidence-review-20261105` | `e5a8b7fcaf99e73a0a639c6561d2177163dbf64e` | 193 | 6 | Six commits outside main, including the original R3 lineage |
| `experiment/r3-public-data-validation` | `0897c9b2bb1abd2836e262c708df1869ca38680d` | 193 | 5 | #1 closed unmerged; original commit pinned by B1 provenance |
| `experiment/r3-review-main-20261105` | `87be0fc7259bd5a33f8a36288f6279661e399ee6` | 168 | 0 | Retain; existing local worktree |
| `experiment/r6-nationwide-catalog` | `87561cf7dbebc865b361fb82c56c8fdc9ea639ae` | 132 | 0 | Retain; existing local worktree |
| `experiment/r7-data-purity` | `35b309aeea6816ba05c1b397abe44bbebb1dcb5e` | 137 | 0 | Retain; outside C0–C3 allowlist |
| `experiment/r8-a-api-transfer` | `bfeefcf820d4eaf125a79675cbc4842e76abba6f` | 127 | 0 | Retain; existing local worktree |
| `experiment/r8-b-legal-api` | `51630bf1af3ee60990226a4a4aab471383b573df` | 121 | 0 | Retain; existing local worktree |
| `experiment/r8-c-coverage` | `258d0f5bd0786ead2b0b09a3ad9377b74be5c7f7` | 123 | 0 | Retain; existing local worktree |
| `experiment/r8-official-evidence` | `8c9590ef423ed7e4595002b4717b37de7ed1c089` | 121 | 0 | Retain; existing local worktree |
| `experiment/r9-financial-generalization` | `4765f45771cb5176bf8313eb3de96a85e9bc5f50` | 129 | 0 | Retain; outside C0–C3 allowlist |
| `experiment/rv1-react-parity` | `a8f4941c5e15f6d21dda694723b9a3679ff9829e` | 63 | 0 | Retain; existing local worktree |
| `experiment/v2-financial-validation` | `cb192461de735499716876704e6f28152cc03ccf` | 112 | 1 | #31 closed unmerged; independent evidence |
| `feat/b1-r3-data-adapter` | `e19f1025e77766f3a9aa6e90cd5bb7fa7bc3caa5` | 172 | 0 | Retain; existing local worktree |
| `feature/b2-main-engine-adoption` | `0ea4b80102bf17c7fd7d123654488994c36d675a` | 153 | 1 | #14 closed unmerged |
| `feature/b2-screening-adapter` | `646e35f4f4e4f286e2299d9a50292c14bcb226a9` | 168 | 2 | #12 closed unmerged |
| `feature/dev1-c1-finance-integration` | `5f15419c6ffacad9c25587377c5656d0720b1edb` | 177 | 0 | Retain; outside C0–C3 allowlist |
| `feature/dev1-model-contract` | `9471752f9193505cf8848e791a63d729ae9de2cb` | 174 | 0 | Retain; outside C0–C3 allowlist |
| `feature/dev2-dev3-review-ui` | `fe58e7d48ee4b8e0f47ef6e26c65c7d59acf6435` | 153 | 4 | #16 closed unmerged |
| `feature/dev2-dev3-ui-clean-main` | `e16025db70262aebf159c99cf1492fa7985ece86` | 141 | 0 | Retain; outside C0–C3 allowlist |
| `feature/dev2-selected-source-main` | `a2aeaaefdee9469aa151c371d5ace89c37ca0009` | 131 | 2 | #25 closed unmerged |
| `feature/dev4-a-claim-boundary` | `bae3d2790f5d5c9cddfa049c52e622ace9df4702` | 111 | 0 | Retain; outside C0–C3 allowlist |
| `feature/dev4-b-claim-ui` | `bf897984e4be2d685727c39f559ac7190cf9a12c` | 112 | 2 | #33 closed unmerged |
| `feature/dev5-finance-safety` | `65b30f274f6baa296319a7f8eaa1d6f51408586e` | 112 | 2 | #32 closed unmerged |
| `feature/r5-input-validation` | `9565ad00278bafa0076ba2a5e8cca2765f47ce45` | 145 | 0 | Retain; existing local worktree |
| `feature/rt1-react-contracts` | `35b8599a63dcbafb6ca1719677966e6ecfefb9fd` | 65 | 0 | Retain; existing local worktree |
| `feature/rt3-cp1` | `c00ac7612b53730f3fdd67b4a21281311d8ea04d` | 61 | 0 | Retain; outside C0–C3 allowlist |
| `feature/rt3-cp2` | `6bce4433c1b9ca3f536f8db672a565825311b462` | 60 | 0 | Retain; outside C0–C3 allowlist |
| `feature/rt3-cp3` | `b64b008f704866bdd189ef2ac75886db8df58c88` | 59 | 0 | Retain; outside C0–C3 allowlist |
| `feature/rt3-cp4` | `aa97865828f36371c42d4f7b39af60ce1e4a76c7` | 57 | 0 | Retain; existing local worktree |
| `feature/rt3-cp5` | `7d2d4c13663b9314bd1f2755fb783d799ff353c4` | 58 | 0 | Retain; outside C0–C3 allowlist |
| `feature/rt5-cutover` | `26fce64ca245f8dc1d1ca76738ebe7f6c0912083` | 51 | 0 | Retain; existing local worktree |
| `feature/rt6-react-entry` | `77097f8669a9755376481a81e94bfb7c5fb8732a` | 48 | 0 | Retain; outside C0–C3 allowlist |
| `feature/rt6-react-parity` | `56fcd16f26fe3abc445d1117164259ef2e326ee5` | 49 | 0 | Retain; outside C0–C3 allowlist |
| `feature/v1-alpha-independent-deltas` | `5bd47f12650f3692653dd13347ced09f4e70dbf3` | 141 | 0 | Retain; outside C0–C3 allowlist |
| `feature/x1-consumer-contract` | `d3e4d50ba84d7a46d2308796bea1de8ce5b516d8` | 168 | 3 | #11 closed unmerged |
| `feature/x1-recovery-main` | `c1fa0e618f757488dc0a432e796331860d870f2f` | 150 | 0 | Retain; outside C0–C3 allowlist |
| `fix/b3-contract-remedies-20261108` | `47afabd5cb18119b5ece0d014e9ba649975c7198` | 35 | 1 | #64 open |
| `integration/dev2-dev4b-review-ui-20261107` | `95b82ae9e0294a6ca4ab80c6f4f37e7b27ec017d` | 74 | 0 | Retain; outside C0–C3 allowlist |
| `integration/dev4a-dev5-finance-20261107` | `15f3f76f2de34fe0c8fd19d210bf5ab4bcd140ab` | 93 | 0 | Retain; outside C0–C3 allowlist |
| `main` | `9bec4a7447e2daeb932774ee28772ae15cd52396` | 0 | 0 | Default branch |

## Artifact retention and replay

The baseline has **451 tracked paths** and **19,217,026 bytes** under `experiments/` (sum of uncompressed Git blob sizes by path). The manifest below lists every experiment path at least **100,000 bytes** (29 paths), using SHA-256 of the committed bytes. Sizes measure the tree snapshot, including duplicate paths. They do not measure network transfer or packed history.

| Group | Observed dependency and reproduction path | Disposition |
| --- | --- | --- |
| R8-C scalar coverage and format tables | [`measure.py report`](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/measure.py) and [`formats.py build`](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/formats.py) use committed scalar evidence and the pinned catalog/protocol. [Tests](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/tests/) read coverage rows, format cells and summary CSV. [CI](../.github/workflows/r8-coverage.yml) compares regenerated outputs. `thematic_inventory.json` is an input to both builds; the failure matrix is also referenced from the R8-A register. | Archived at the pinned commit; see [offline replay](R8_C_ARCHIVE.md). Exact full geometry replay requires the original private captures and checkpoints; a fresh live run yields a new observation. |
| R6 catalog and R7 duplicate | [R6 `validate.py`](../experiments/r6-nationwide-catalog/validate.py) validates pins and generates `records.json` and `seoul_crosswalk.json` from frozen sources. R6 [CI](../.github/workflows/r6.yml) checks reproducible reports. R8-A and R8-C consume R6 `raw/molit.csv`; [R7 `purity.py`](../experiments/r7-data-purity/purity.py) reads its own path and [manifest](../experiments/r7-data-purity/input_manifest.json). | Keep both paths. Both CSV paths use the same Git blob and SHA-256. Dropping one would break a pinned path without removing that blob from Git. |
| R3 samples and snapshot diff, plus B1 replay | [R3 closure](../experiments/r3-public-data-validation/reports/closure-20261105/validation_report.md) records source and replay limits. [C3-D audit](B1_R3_EVIDENCE_AUDIT.md) maps 21 imports and 13 recorded bodies. [B1](../services/data_adapter/service.py) verifies recorded runtime/body hashes. The original R3 branch contains the commit pinned in [B1 provenance](../services/data_adapter/r3_imports.json). | Keep dated samples, generated comparison, B1 imports and recorded replay paths. The 19 equal pairs in C3-D do not clear dependency or source-retention gates. |
| R5 scenarios and R9 finance | [R5 guide](../experiments/r5-input-validation/README.md), [input lock](../experiments/r5-input-validation/source_lock.json) and [workflow](../.github/workflows/r5.yml) bind synthetic/derived scenarios to pinned inputs and model versions. [R9](../experiments/r9-financial-generalization/README.md) preserves scenario and paper lineage, with [tests](../experiments/r9-financial-generalization/tests/test_financial_generalization.py) pinning reused source and fixture bytes and [CI](../.github/workflows/r9-financial.yml) replaying the reports. | Keep model evidence, provenance locks, fixtures and outputs. Original external R9 documents stay in private local storage under the existing evidence rules. |
| R8-A error register and R8-B evidence | [R8-A feedback](../experiments/r8-api-transfer/ERROR_FEEDBACK.md) and its JSON preserve resolution links and dated failure details. [R8-B](../experiments/r8-legal-api/README.md) links dated backend observations to its [replay runner](../experiments/r8-legal-api/run_hub_backend.py) and [offline tests](../experiments/r8-legal-api/tests/). The stored live calls and BuildingHUB outputs preserve the observed run. | Keep dated observations and replay fixtures. Generating comparable new outputs requires the appropriate frozen inputs or a separately authorized new acquisition. |
| R2/C1 runtime promotion and G1 | The [engine extraction record](ENGINE_EXTRACTION.md) explains runtime ownership and preserved upstream inputs. [G1 evidence](../experiments/g1-official-boundary/README.md) distinguishes historical parcel evidence from current legal geometry. | Keep the independently pinned source and fixture paths, even when runtime bytes match. |

R6's seven raw source hashes match its [manifest](../experiments/r6-nationwide-catalog/source_manifest.json). The R7 catalog and R8-C catalog/protocol hashes match their published pins. For byte-sensitive Windows verification use a fresh clone with `-c core.autocrlf=false` and a writable temp directory. Hash Git blobs directly when comparing historical bytes.

### Large files retained in place

| Baseline path | Bytes | SHA-256 |
| --- | ---: | --- |
| [`experiments/r8-c-coverage/reports/coverage_matrix.json`](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/reports/coverage_matrix.json) | 4,464,507 | `79611d5c1725ff6cdfc6f5a6774e9b1fc5b196063747accb3eaeb5a9a42a4d98` |
| [`experiments/r8-c-coverage/reports/failure_matrix.json`](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/reports/failure_matrix.json) | 3,129,143 | `adf7180c4a033829f3b63b665c69113116d49515a4d952d157faf091d3088d53` |
| [`experiments/r8-c-coverage/reports/thematic_inventory.json`](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/reports/thematic_inventory.json) | 2,261,409 | `97682c82da480c0112178d10d025846c337649c3beec902f1d4b51f2e46ad0a7` |
| [`experiments/r8-c-coverage/reports/format_stage_coverage.json`](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/reports/format_stage_coverage.json) | 727,697 | `269a9d0b8e925d135ba1d963604cea92d4ca79d0a9b127a1693848c9f461396d` |
| [`experiments/r8-c-coverage/reports/coverage_summaries.csv`](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/reports/coverage_summaries.csv) | 605,201 | `43a987d89daf8f06e4cff08266519e667353008b59a465e682ca0d206cdada89` |
| [`experiments/r6-nationwide-catalog/reports/records.json`](../experiments/r6-nationwide-catalog/reports/records.json) | 542,635 | `02136357399b01f48dadc5e4c11c6191a2dd35bb1fb707f82ac5e10691753db1` |
| [`experiments/r6-nationwide-catalog/raw/gyeonggi.html`](../experiments/r6-nationwide-catalog/raw/gyeonggi.html) | 435,875 | `e6e32db521672bfdb87c1bebbe35acfe49b121943929e571eaaf58c4bd1f19c3` |
| [`experiments/r8-legal-api/reports/administrative_backend.json`](../experiments/r8-legal-api/reports/administrative_backend.json) | 365,708 | `0809f7693033157bac20f2e5173049f18309d4bae123425fb739ea37b975f4fe` |
| [`experiments/r8-c-coverage/reports/format_stage_coverage.csv`](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/reports/format_stage_coverage.csv) | 319,763 | `60093fc481eb6d33fd5d05782daee2a1ce9ab138aa19f44bb04485d7bb15499b` |
| [`experiments/r3-public-data-validation/data/samples/localhost-zones-20261105-zone.txt`](../experiments/r3-public-data-validation/data/samples/localhost-zones-20261105-zone.txt) | 212,979 | `4dab3ac00e0189190765c61f34bdc6816fbfa1f087089c0078995b8fdb460a91` |
| [`experiments/r6-nationwide-catalog/raw/catalog.html`](../experiments/r6-nationwide-catalog/raw/catalog.html) | 208,777 | `a64ee1d869bfa90dee016033345085950f89c624c6046676309b8aa62eb483b6` |
| [`experiments/r8-legal-api/reports/live_calls.json`](../experiments/r8-legal-api/reports/live_calls.json) | 202,823 | `595307dff3cad091e6813fea166000e5ce7a08f69b7840e93bbe351582ff58d5` |
| [`experiments/r8-api-transfer/reports/error_feedback.json`](../experiments/r8-api-transfer/reports/error_feedback.json) | 198,532 | `951bbb6b1fb03bdefabd945d49caaf4e469f96153e7de4588bf0a8a9f8c8af7e` |
| [`experiments/r6-nationwide-catalog/reports/seoul_crosswalk.json`](../experiments/r6-nationwide-catalog/reports/seoul_crosswalk.json) | 190,549 | `935f6afad71eb60f17ee63b503299aab2d299721be4d2563c3795fd68a2c790d` |
| [`experiments/r8-c-coverage/reports/source_format_jurisdiction_matrix.json`](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/reports/source_format_jurisdiction_matrix.json) | 190,205 | `bf902c6e2f2d69fa01f908c8999080467cacfc40e570bd2d2e0da31fe1614784` |
| [`experiments/r8-api-transfer/ERROR_FEEDBACK.md`](../experiments/r8-api-transfer/ERROR_FEEDBACK.md) | 184,414 | `ab60a57b68e68685b91c48b77ba32c5395c6cb71836810786a1a216dbf20a062` |
| [`experiments/r3-public-data-validation/data/samples/localhost-param-20261105-wms-localhost.txt`](../experiments/r3-public-data-validation/data/samples/localhost-param-20261105-wms-localhost.txt) | 161,751 | `9ff5a3afd9176cb4707f778385b2598e7d41c2821159e7a2c08fcf8b840b320e` |
| [`experiments/r3-public-data-validation/reports/snapshot_diff.json`](../experiments/r3-public-data-validation/reports/snapshot_diff.json) | 160,682 | `a0b1b1124b9a1901d26a93a7ffb95ac03ad5f39b56213408ae0d095f73704d65` |
| [`experiments/r5-input-validation/reports/baseline_result.json`](../experiments/r5-input-validation/reports/baseline_result.json) | 145,020 | `f6ad21fca28d1d99e50e2baac83a706d5da35b70feaca7c6b77aa9b9e75ebced` |
| [`experiments/r5-input-validation/reports/rate_700bps_result.json`](../experiments/r5-input-validation/reports/rate_700bps_result.json) | 145,020 | `09c05cb722c43df8f1bc8c9093df3eb9ed6457934e79dcea0ba8e899d76a82b0` |
| [`experiments/r8-legal-api/reports/buildinghub_evidence.json`](../experiments/r8-legal-api/reports/buildinghub_evidence.json) | 138,145 | `a8a1c85697662ebd952908d4b489e5eeceedd8a174846d761f61c3ffb4870f19` |
| [`experiments/r6-nationwide-catalog/reports/review_dispositions.json`](../experiments/r6-nationwide-catalog/reports/review_dispositions.json) | 134,245 | `dbb611f6dd8a4191396205609d99f706b8669e178820b92c82feee4d5c14217b` |
| [`experiments/r6-nationwide-catalog/raw/molit.csv`](../experiments/r6-nationwide-catalog/raw/molit.csv) | 123,933 | `0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6` |
| [`experiments/r7-data-purity/raw/molit.csv`](../experiments/r7-data-purity/raw/molit.csv) | 123,933 | `0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6` |
| [`experiments/r8-legal-api/fixtures/real_site_legal_sources.json`](../experiments/r8-legal-api/fixtures/real_site_legal_sources.json) | 119,353 | `c962409675e43997204fe8cdec9c709b486cfb123c7595a695466beae18a17fd` |
| [`experiments/r5-input-validation/reports/unknown_result.json`](../experiments/r5-input-validation/reports/unknown_result.json) | 114,307 | `4b9166dbf869530e2a09fcce37a753df470ad05bd63b65320e54402e2fb38e67` |
| [`experiments/r3-public-data-validation/data/samples/review-gocheok-boundary-2018.png`](../experiments/r3-public-data-validation/data/samples/review-gocheok-boundary-2018.png) | 107,429 | `3a810019792968f1e1e70e0b747926cc3854adb20d7958c8b928e3331c545264` |
| [`experiments/r8-c-coverage/reports/source_format_jurisdiction_matrix.csv`](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/reports/source_format_jurisdiction_matrix.csv) | 104,502 | `da7a345e50d229e6814b1ab89f473a51eb080a5447a58e0c892395ab1486b6c5` |
| [`experiments/r6-nationwide-catalog/raw/seoul.xlsx`](../experiments/r6-nationwide-catalog/raw/seoul.xlsx) | 104,354 | `5c66b8d7ff247813321ecdca861ca8e3659cc6057fa2f806cffe59b9d9b2c371` |

## Rights, ownership and later retention decisions

- R6 records the catalog's use terms and attribution in its [source record and README](../experiments/r6-nationwide-catalog/README.md). Those terms do not establish rights for linked regional material, third-party attachments, combined spatial outputs or API operation. [G1](../experiments/g1-official-boundary/reports/gis_validation_report.md) records the KOGL Type 4 restriction on its reference material. [R3](../experiments/r3-public-data-validation/reports/closure-20261105/validation_report.md), [R8-A](../experiments/r8-api-transfer/README.md), [R8-B](../experiments/r8-legal-api/README.md) and [R8-C](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/README.md) record separate account/serving/caching/redistribution gates. No independent provider grant, private-capture availability, current legal boundary/PNU validation or release readiness was verified in C4.
- Preserve the GitHub evidence and exact source pins. Keep the Notion task entry to the decision, limitations, handoff and PR link. Restricted originals, private captures and credentials follow the existing owner-controlled storage rules. Production and commercial permission checks remain with the service account/data governance and I2 owners, and regulatory applicability with the existing research and regulatory owners.
- A future removal or relocation needs a durable immutable source or a deterministic restore path, matched digests, verified references and consumers, an offline replay from a fresh checkout, and the relevant rights/owner decision. Equal content or a successful build alone is insufficient. C4 changes no artifacts, application behavior, or rule activation.
