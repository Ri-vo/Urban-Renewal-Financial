# Review React frontend


## peak 디자인 v0.3

확정안 `peak-design-v0.3.zip`의 7개 보드를 기존 Review API에 연결합니다. 캔버스 런타임과 Finance 시연 계산은 포함하지 않습니다.

| 경로 | 화면 |
| --- | --- |
| `/` | 랜딩 |
| `/#/home` | 업무 홈 · 업무 시작 / 기존 제안 검토 |
| `/#/atlas` | 후보 탐색 |
| `/#/screening` | 자료 확인 · 근거 열람 |
| `/#/spatial` | 물량 편집 / Plan A/B 비교 |
| `/#/finance` | 사업수지 · 월별 원장 · 시나리오 비교 |
| `/#/decision` | 판단·근거·메모 |

`src/shared/design/theme.css`가 D13 테마를 소유합니다. 예전 feature 스타일은 CSS `legacy` 레이어로 유지합니다. 화면 이동 시 검토 컴포넌트를 유지하며 입력 변경으로 무효화된 결과는 표시하지 않습니다.

- 물량 편집은 기존 계약의 건축면적만 수정합니다. 세대수·단위면적은 읽기 전용입니다.
- 금융 입력 단위는 기존 계약의 원·m²·bps를 보존합니다. 그래프는 현재 API의 월말 현금·미충당 부족액을 사용하며 고정 PF 한도를 만들지 않습니다.
- `python -m tests.peak_design_browser`는 빌드 후 7개 화면과 이동·재계산·판단 복원을 점검하고 `tmp/peak-design-v03/`에 화면을 저장합니다.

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
