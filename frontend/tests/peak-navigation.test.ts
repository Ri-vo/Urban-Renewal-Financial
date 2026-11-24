import assert from 'node:assert/strict';
import test from 'node:test';
import { managementIdFromHash, pageFromHash, pages } from '../src/shared/design/WorkspaceShell';

test('approved screens, including project management, have stable refreshable locations', () => {
  assert.equal(pageFromHash(''), 'landing');
  assert.equal(pageFromHash('#/'), 'landing');
  for (const page of pages) assert.equal(pageFromHash(`#/${page}`), page);
  assert.equal(pageFromHash('#/manage'), 'manage');
});

test('in-page evidence and landing anchors do not replace the active screen', () => {
  for (const anchor of ['#faq', '#flow', '#finance-inputs', '#decision-brief-heading', '#/unknown', '#/../finance']) {
    assert.equal(pageFromHash(anchor), null);
  }
});

test('managed project deep links retain the actual ID, never select the fixture', () => {
  assert.equal(pageFromHash('#/management/real-1'), 'manage');
  assert.equal(pageFromHash('#/manage/real-2'), 'manage');
  assert.equal(managementIdFromHash('#/management/real-1'), 'real-1');
  assert.equal(managementIdFromHash('#/manage'), null);
  assert.equal(pageFromHash('#/management/../x'), null);
});
