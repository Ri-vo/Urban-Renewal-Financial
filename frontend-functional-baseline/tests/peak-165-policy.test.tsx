import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { renderToStaticMarkup } from 'react-dom/server';
import { Landing } from '../src/features/landing/Landing';
import { Screening165 } from '../src/features/peak-165/Screening165';
import { Management165, type ManagementData165 } from '../src/features/peak-165/Management165';

const noOperation = () => {};

test('O6=B Landing matches #165 three-item header and contains no workspace CTA', () => {
  const html = renderToStaticMarkup(<Landing />);
  const header = html.split('</header>')[0] ?? '';
  assert.match(header, /이용 흐름/);
  assert.match(header, /근거 원칙/);
  assert.match(header, /자주 묻는 질문/);
  assert.doesNotMatch(header, /href="#\/home"/);
  assert.doesNotMatch(header, />업무 홈</);
});

test('O3=A unsupported screening actions retain visible disabled controls', () => {
  const axes = [{
    key: 'catalog', label: '후보 목록', status: '미확인', source: '미확인',
    asOf: '미확인', scope: '미확인', reason: '자료 없음',
    nextAction: '근거 확인', guidance: '전문가 확인',
  }];
  const html = renderToStaticMarkup(<Screening165 axes={axes} selected="catalog" onSelect={noOperation} />);
  assert.match(html, /disabled=""[^>]*>자료 요청하기/);
  assert.match(html, /disabled=""[^>]*>파일 올리기/);
});

test('O5=A unsupported management recalculate has no success simulator', () => {
  const project: ManagementData165 = {
    id: 'case', title: '사업지 미확인', proposalId: 'source',
    baselineVersion: 1, forecastVersion: 1,
    owner: null, startDate: '2026-11-23',
    milestones: [], risks: [], changes: [], actuals: [],
  };
  const html = renderToStaticMarkup(<Management165
    project={project} tab="fund" onTab={noOperation} months={[]}
    selectedMilestone={null} onMilestone={noOperation}
    selectedRisk={null} onRisk={noOperation} riskOwner="" onRiskOwner={noOperation}
    riskDue="" onRiskDue={noOperation} onSaveRisk={noOperation} saving={false}
    selectedMonth={null} onMonth={noOperation} message="" onHome={noOperation}
  />);
  assert.match(html, /disabled=""[^>]*>최신 전망 재계산/);
  assert.match(html, /미산정/);
});

test('O1/O2 CSS leaves inactive screens hidden and technical data collapsed', () => {
  const css = readFileSync('src/features/peak-165/peak165.css', 'utf8');
  const component = readFileSync('src/main.tsx', 'utf8');
  assert.match(css, /\.v165-home\[hidden\]/);
  assert.match(css, /display: none !important/);
  assert.match(component, /<summary>기술 자료·세션 확인 도구<\/summary>/);
});
