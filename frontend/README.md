# Review React frontend


## peak 디자인 v0.4

2026-11-23 확정 시안([Claude Design 캔버스](https://claude.ai/artifact/27FyKfADVyxeZNRgXq2dmE))을 v0.3 구조 위에 반영했습니다. 기존 Review API 연결과 상태 규칙은 바꾸지 않았습니다.

| 경로 | 화면 |
| --- | --- |
| `/` | 랜딩 |
| `/#/home` | 업무 홈 · 업무 시작 / 기존 제안 검토 · 관리 중인 사업 |
| `/#/atlas` | 사업지 탐색 |
| `/#/screening` | 확인 항목 점검 |
| `/#/spatial` | 물량 편집 (A/B 비교를 한 페이지에 표시) |
| `/#/finance` | 사업수지와 월별 자금 흐름 |
| `/#/decision` | 판단과 근거 |
| `/#/manage` | 정비 사업 관리 · 일정·선행조건 / 위험·조치 / 경제성·자금 |

- `src/shared/design/theme.css`가 테마를 소유합니다. v0.4 변경은 파일 끝의 `peak v0.4` 블록에 모았습니다. 글꼴은 `@fontsource-variable/noto-sans-kr`로 같은 출처에서 제공합니다.
- 사이드바는 작업 단계별로 접고 펼 수 있는 그룹입니다. 사업관리 아래에는 등록된 관리 사업 목록이 표시됩니다.
- `src/features/project-management/`의 정비 사업 관리 화면은 **합성 fixture**(`model.ts`)로 동작합니다. 관리 사업 전환·저장·변경 영향 API가 확정되면 `managedProjects`, `schedule`, `risks`, `forecast`, `months*`, `evidence`를 API 응답으로 바꿉니다. `TODO(API)` 표시가 저장·재계산 요청 자리입니다.
- `python -m tests.peak_design_browser`는 빌드 후 화면과 이동·재계산·판단 복원·사업관리 흐름을 점검하고 `tmp/peak-design-v04/`에 화면을 저장합니다.

The Python Review server serves the built React app at `http://127.0.0.1:8767/`.
See the [startup and browser replay instructions](../services/review_ui/README.md).

For development, run the Python server and then `npm --prefix frontend run dev`.
Open `http://127.0.0.1:5173/`. The Vite development server and built preview
(`npm --prefix frontend run preview`, port 5174) proxy `/health` and `/api` to
the same offline Review/X1 provider. Use Node 22+ locally (CI uses Node 22)
and an LF checkout on Windows.

## Source map

- `src/main.tsx` composes the product. `src/features/` groups the workspace, site selection, screening, evidence, finance, spatial studio, redevelopment, risk, scenario comparison, decision brief, and recorded rebinding.
- `src/shared/ui/` holds UI shared by product and previews. `src/previews/` contains the design preview entry points and their shared controls; each preview uses a descriptive HTML entry point.
- `src/labs/spatial-reference/` contains the gated SP2 lab. Shared API, wire contracts, and state remain in `src/`.

## RT3 interfaces

- `src/contracts.ts` provides inferred TypeScript types and wire validators. The validators cover
  session and comparison bindings, display-critical fields, and the merged Claim and Finance
  Safety contracts. Provider-owned nested inputs/evidence remain intact for round trips. Consult
  the [Review API contract](../services/review_ui/API_CONTRACT.md) and linked schemas before using
  an opaque nested field in a screen.
- `createApiClient()` supports health, offline examples, source inspection, explicit source selection,
  session create/refresh/delete, existing X1 commands, and comparison. Retain the returned session
  as the next command base. For a failed or timed-out write, refresh before continuing. Replay
  only the same command against its original base and operation ID if recovery requires an exact
  retry. Session identity and source snapshot must match. Input revision, command event, and
  calculation sequence have separate meanings.
- `LatestRequest` publishes only the latest outcome for a slot, including errors. Keep a scope
  per source, session, or comparison operation stream. Invalidate dependent scopes when their
  source or inputs change and on unmount. Serialize writes per session. Cancellation suppresses
  late publication and may still leave a completed server operation. Apply accepted outcomes in
  the synchronous callback and clear comparison data when either session changes.
- Import `reviewState` from `src/state.ts` to reuse the Claim, Finance Safety,
  and input-only persistence rules. Call `hideResult` before dispatching edits, Undo, or
  recalculation, then use `currentResult` and `currentComparison` for renderable output.
  Null and numeric zero are distinct. Only the server computes deltas and finance outputs.
  React stores inputs, source selection/snapshot and review context under
  `urban-review-react-context`. Older same-origin saved drafts are still readable.
  Recreate sessions from restored inputs and explicit source context, then reattach
  screening and recalculate under the current versions.

## Validation

From `frontend/` run `npm run typecheck`, `npm test`, and `npm run build`.
From the repository root run the Python baseline and the RT1 fixture and HTTP suites.

```sh
python -m tools.verify root
python -m tests.rt1_http_runner
```

The RT1 suite generates the five X1 examples and eight Review source cases from the Python
providers, including the recorded Site and simulated empty/error/stale fixtures. It exercises
the React state selectors, renders components and checks the live loopback API for fallback,
conflicts, job completion, stale output and Undo.

## Atlas map handoff

- D1/D4 can place `AtlasMap` alongside the candidate list. Pass eligible marker
  props, the current candidate ID, the busy state, and the existing candidate
  selection handler. Keep the list and confirmation controls independently usable.
  Marker selection updates the candidate and clears confirmation. Only the existing
  confirm-and-connect action submits the Site ID and B1 snapshot to Review/X1.
- The inline style uses a plain background with no tile, sprite, or glyph
  provider. Geometry must be a B1 Point with explicit synthetic provenance.
  The normal offline fixtures have no displayable positions. Gocheok 4 keeps
  Unknown geometry and the explicit Recorded path. A future basemap or real-site
  overlay requires separate provider terms, data display rights and provenance.
- DEV2/I1 can replay `python -m tests.fm1_browser tmp/fm1-browser` and
  `python -m tests.rt6_browser tmp/rt6-browser` after building, with Chrome and
  Python Playwright installed. FM1 supplies two points in the test server only.
  The replay covers keyboard and pointer selection, explicit confirmation,
  context loss, an unavailable map bundle, and the existing finance boundary.
