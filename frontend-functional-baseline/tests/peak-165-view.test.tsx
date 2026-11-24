import assert from 'node:assert/strict';
import test from 'node:test';
import { renderToStaticMarkup } from 'react-dom/server';
import { Workspace165Header, Workspace165Start, Workspace165Review } from '../src/features/peak-165/Workspace165';

test('Home uses approved #165 heading, four counters, three separate entry vectors and management section', () => {
  const header = renderToStaticMarkup(<Workspace165Header tab="start" onTabChange={() => {}} counts={[
    { label: '검토 중인 제안', value: 3 }, { label: '사업지 연결', value: 2 },
    { label: '수동 보류', value: 1 }, { label: '보관함', value: 0 },
  ]}/>);
  assert.match(header, /업무 시작하기/);
  assert.equal((header.match(/<dt>/g) ?? []).length, 4);
  assert.match(header, /aria-selected="true"/);

  const start = renderToStaticMarkup(<Workspace165Start entries={[
    { id: 'atlas', eyebrow: '후보 탐색', title: '새 사업지 찾기', description: '후보를 확인', actionLabel: '후보 탐색 열기', onOpen: () => {} },
    { id: 'proposal', eyebrow: '기존 제안', title: '받은 제안 검토', description: '제안을 확인', actionLabel: '제안 목록 열기', onOpen: () => {} },
    { id: 'assumed', eyebrow: '명시 가정', title: '가정으로 경제성 검토', description: '가정 분석', actionLabel: '가정 분석 열기', onOpen: () => {} },
  ]} managed={{ status: 'ready', projects: [] }} onRetryManagement={() => {}} />);
  assert.equal((start.match(/v165-entry-card/g) ?? []).length, 3);
  for (const name of ['atlas', 'proposal', 'assumed']) assert.match(start, new RegExp('/design/peak-v04/' + name + '.svg'));
  assert.match(start, /관리 중인 사업/);
  assert.match(start, /관리 중인 사업이 없습니다/);
});

test('Review preserves #165 toolbar/list/detail/memo/independent action without placeholder proposal data', () => {
  const markup = renderToStaticMarkup(<Workspace165Review
    proposals={[]} selected={null} search="" onSearchChange={() => {}} showArchived={false}
    onToggleArchived={() => {}} onCreate={() => true} onOpen={() => {}} onArchive={() => {}}
    onResume={() => {}} onEvidence={() => {}} onIndependent={() => {}}
    memo="" onMemoChange={() => {}} onSaveMemo={() => {}} onUpdateMetadata={() => {}} busy={false}
  />);
  assert.match(markup, /화면에 제안 추가/);
  assert.match(markup, /보관함 보기 · 0건/);
  assert.match(markup, /현재 검토 대상/);
  assert.match(markup, /목록에서 검토할 제안을 선택하세요/);
  assert.doesNotMatch(markup, /원가 범위 추가 확인/);
});
